#!/usr/bin/env python3
"""
Gera o Reel de cada carrossel pendente: o mesmo ceu do Decano (estrelas,
roda do zodiaco, planetas) com as frases aparecendo em dois tempos e uma
trilha ambiente original, sintetizada aqui mesmo (sem direitos de terceiros).

Saida: cards/reels/<nome-do-carrossel>.mp4, registrado no item como "reel".
Roda depois de gerar_cards.py, no mesmo workflow. Falhar aqui nunca derruba
a geracao dos cards.
"""

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from comum import RAIZ, gravar_fila, ler_fila

QUANTOS = int(os.environ.get("REEL_MAX", "2"))
FPS = 24
DURACOES = [3.8] + [4.7] * 6 + [4.4]
PAGINA = Path(__file__).parent / "reel" / "anim.html"


def achar_ffmpeg() -> str:
    """O ffmpeg do sistema, ou um binario estatico via pip quando o runner nao tem."""
    achado = shutil.which("ffmpeg")
    if achado:
        return achado
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "imageio-ffmpeg"], check=True)
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def garantir_numpy():
    try:
        import numpy  # noqa: F401
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "numpy"], check=True)


def trilha(caminho: Path, dur: float, cenas: list[float]) -> None:
    """Pad ambiente lento, sinos esparsos e um sininho a cada troca de cena."""
    import numpy as np

    sr = 44100
    n = int(sr * dur)
    t = np.arange(n) / sr
    rng = np.random.default_rng(3)

    def mid(m):
        return 440 * 2 ** ((m - 69) / 12)

    acordes = [[50, 57, 60, 64, 65], [46, 53, 57, 62, 64], [43, 50, 58, 62, 65], [45, 52, 57, 62, 64]]
    pad = np.zeros(n)
    seg = dur / 4
    for k, ac in enumerate(acordes * 2):
        s0 = int(k * seg / 2 * sr)
        if s0 >= n:
            break
        s1 = min(n, int((k + 1) * seg / 2 * sr + sr * 3))
        tt = t[s0:s1] - t[s0]
        env = np.clip(np.minimum(1, tt / 3.0) * np.minimum(1, (tt[-1] - tt) / 3.0), 0, 1) ** 1.5
        x = np.zeros(len(tt))
        for m in ac:
            f = mid(m)
            for det in (-0.07, 0, 0.09):
                ph = rng.uniform(0, 6.28)
                x += (np.sin(2 * np.pi * f * (1 + det / 100) * tt + ph)
                      + 0.35 * np.sin(2 * np.pi * 2 * f * (1 + det / 100) * tt + ph * 1.3)
                      + 0.12 * np.sin(2 * np.pi * 3 * f * tt + ph))
        pad[s0:s1] += x * env * (0.75 + 0.25 * np.sin(2 * np.pi * 0.11 * tt + k)) / (len(ac) * 3)

    bell = np.zeros(n)
    notas = [74, 77, 81, 79, 86, 84, 77, 81]
    for i, tm in enumerate(np.arange(1.2, dur - 2, 2.3)):
        f = mid(notas[i % len(notas)] + (12 if i % 5 == 4 else 0))
        s0, L = int(tm * sr), int(3.2 * sr)
        tt = np.arange(L) / sr
        e = np.exp(-tt * 1.5) * np.minimum(1, tt / 0.004)
        y = (np.sin(2 * np.pi * f * tt) + 0.4 * np.sin(2 * np.pi * f * 2.01 * tt) * np.exp(-tt * 2)
             + 0.2 * np.sin(2 * np.pi * f * 3.99 * tt) * np.exp(-tt * 4)) * e
        fim = min(n, s0 + L)
        bell[s0:fim] += y[:fim - s0] * 0.10

    chime = np.zeros(n)
    for tm in cenas:
        f = mid(86)
        s0, L = int((tm - 0.05) * sr), int(2.2 * sr)
        if s0 >= n:
            continue
        tt = np.arange(L) / sr
        y = np.sin(2 * np.pi * f * tt) * np.exp(-tt * 2.6) + 0.5 * np.sin(2 * np.pi * f * 1.5 * tt) * np.exp(-tt * 3.2)
        fim = min(n, s0 + L)
        chime[s0:fim] += y[:fim - s0] * 0.07

    x = pad * 0.9 + bell + chime
    irl = int(3.5 * sr)
    ir = rng.standard_normal(irl) * np.exp(-np.arange(irl) / sr * 1.6)
    ir /= np.abs(ir).sum()
    N = 1 << int(np.ceil(np.log2(len(x) + len(ir))))
    wet = np.fft.irfft(np.fft.rfft(x, N) * np.fft.rfft(ir, N))[:len(x)] * 6
    y = x * 0.55 + wet * 0.8
    f = np.fft.rfftfreq(len(y), 1 / sr)
    y = np.fft.irfft(np.fft.rfft(y) / (1 + (f / 6500) ** 4), len(y))
    y *= np.minimum(1, t / 1.5) * np.minimum(1, (dur - t) / 2.5)
    y = y / np.abs(y).max() * 0.85
    st = np.stack([y, np.roll(y, int(0.011 * sr)) * 0.97], 1)
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((st * 32767).astype("<i2").tobytes())


def renderizar(item: dict, destino: Path) -> None:
    from playwright.sync_api import sync_playwright
    from gerar_cards import SIGNOS, rotulo_data

    dados = {"item": {"tema": item["tema"], "gancho": item.get("gancho", ""), "slides": item["slides"]},
             "data": rotulo_data(item), "dados": {k: v[1] for k, v in SIGNOS.items()}, "dur": DURACOES}
    total = sum(DURACOES)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        wav, mudo = Path(tmp) / "trilha.wav", Path(tmp) / "mudo.mp4"
        garantir_numpy()
        ffmpeg = achar_ffmpeg()
        cenas, acc = [], 0.0
        for d in DURACOES[:-1]:
            acc += d
            cenas.append(acc)
        trilha(wav, total, cenas)
        ff = subprocess.Popen(
            [ffmpeg, "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg",
             "-framerate", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "19", "-pix_fmt", "yuv420p", str(mudo)], stdin=subprocess.PIPE)
        with sync_playwright() as p:
            nav = p.chromium.launch()
            pg = nav.new_page(viewport={"width": 1080, "height": 1920})
            pg.goto(PAGINA.resolve().as_uri())
            pg.evaluate("Promise.all(['400 90px Fraunces','500 34px Sans','27px Mono','50px Sym']"
                        ".map(f=>document.fonts.load(f,'ÁáÔ♈ 0')))")
            pg.evaluate("document.fonts.ready")
            pg.evaluate("d=>setup(d)", dados)
            for k in range(int(total * FPS)):
                ff.stdin.write(base64.b64decode(pg.evaluate(f"frame({k / FPS})")))
            nav.close()
        ff.stdin.close()
        if ff.wait() != 0:
            raise RuntimeError("ffmpeg falhou ao montar o video")
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(mudo), "-i", str(wav),
                        "-af", "loudnorm=I=-16:TP=-1.5", "-c:v", "copy", "-c:a", "aac",
                        "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(destino)],
                       check=True)


def main() -> None:
    fila = ler_fila()
    alvo = [i for i in fila if i.get("slides") and not i.get("publicado")
            and not (i.get("reel") and (RAIZ / i["reel"]).exists())][:QUANTOS]
    if not alvo:
        print("Reels: nada a gerar.")
        return
    for item in alvo:
        nome = Path(item["arquivos"][0]).stem.rsplit("-", 1)[0]
        caminho = f"cards/reels/{nome}.mp4"
        print(f"Reels: gerando {caminho}")
        renderizar(item, RAIZ / caminho)
        item["reel"] = caminho
        gravar_fila(fila)
    print(f"Reels: {len(alvo)} video(s) pronto(s).")


if __name__ == "__main__":
    try:
        main()
    except Exception as erro:  # noqa: BLE001
        print(f"Reels: falhou ({erro}). Os cards nao sao afetados.")
