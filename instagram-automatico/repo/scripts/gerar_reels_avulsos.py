#!/usr/bin/env python3
"""
Reels avulsos (rankings e series curtas) para os dias sem carrossel.
Le scripts/reel/reels_avulsos.json, gera cards/reels/avulsos/<id>.mp4 com o mesmo
ceu do Decano e a trilha sintetizada, e acrescenta o item na fila.
Uso: python gerar_reels_avulsos.py <id> [--so-video]
"""
import base64
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from comum import RAIZ
import gerar_reels as G

PAGINA = Path(__file__).parent / "reel" / "anim_curto.html"


def renderizar(r: dict, destino: Path) -> None:
    from playwright.sync_api import sync_playwright

    n = len(r["itens"])
    dur = [3.4] + [4.6] * n + [4.6]
    total = sum(dur)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        wav, mudo = Path(tmp) / "trilha.wav", Path(tmp) / "mudo.mp4"
        G.garantir_numpy()
        ffmpeg = G.achar_ffmpeg()
        cenas, acc = [], 0.0
        for d in dur[:-1]:
            acc += d
            cenas.append(acc)
        G.trilha(wav, total, cenas)
        ff = subprocess.Popen(
            [ffmpeg, "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg",
             "-framerate", str(G.FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "27", "-pix_fmt", "yuv420p", str(mudo)], stdin=subprocess.PIPE)
        with sync_playwright() as p:
            nav = p.chromium.launch()
            pg = nav.new_page(viewport={"width": 1080, "height": 1920})
            pg.goto(PAGINA.resolve().as_uri())
            pg.evaluate("Promise.all(['400 90px Fraunces','500 34px Sans','27px Mono','50px Sym']"
                        ".map(f=>document.fonts.load(f,'ÁáÔ♈ 0')))")
            pg.evaluate("document.fonts.ready")
            pg.evaluate("d=>setup(d)", {"rank": r, "dur": dur})
            for k in range(int(total * G.FPS)):
                ff.stdin.write(base64.b64decode(pg.evaluate(f"frame({k / G.FPS})")))
            nav.close()
        ff.stdin.close()
        if ff.wait() != 0:
            raise RuntimeError("ffmpeg falhou")
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(mudo), "-i", str(wav),
                        "-af", "loudnorm=I=-16:TP=-1.5", "-c:v", "copy", "-c:a", "aac",
                        "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(destino)],
                       check=True)


if __name__ == "__main__":
    alvo = sys.argv[1]
    base = json.loads((Path(__file__).parent / "reel" / "reels_avulsos.json").read_text(encoding="utf-8"))
    r = next(x for x in base if x["id"] == alvo)
    saida = RAIZ / "cards" / "reels" / "avulsos" / f"{alvo}.mp4"
    renderizar(r, saida)
    print("ok", saida)
