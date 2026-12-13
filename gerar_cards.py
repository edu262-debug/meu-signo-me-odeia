#!/usr/bin/env python3
"""
Gerador de cards do Decano / Meu signo me odeia.

Uso:
    python3 gerar_cards.py                      # usa frases.json
    python3 gerar_cards.py outro_lote.json      # usa outro arquivo
    python3 gerar_cards.py frases.json saida/   # escolhe a pasta de saida

Cada entrada de frases.json precisa de: tema, signo, frase.
O glifo e a linha de dados (elemento, modalidade, regente) saem da
tabela SIGNOS abaixo. A palavra ou expressao em {chaves} recebe o ouro.
O tamanho da frase e calculado e ajustado automaticamente ate caber.
"""

import json
import re
import sys
import unicodedata
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parent.parent
FONTES = RAIZ / "fonts"

LARGURA, ALTURA = 1080, 1350
MARGEM_MINIMA = 28          # folga minima entre a frase e o rodape, em px
TAMANHO_MINIMO = 54         # nao reduz a frase abaixo disso

# Tokens do design system Decano, tema Noite.
COR = {
    "surface_100": "#0d101a",
    "hairline": "#2b3243",
    "hairline_strong": "#5d6885",
    "ink": "#f0ece4",
    "ink_muted": "#a2abc0",
    "ouro": "#e4bb72",
    "luar": "#8fa6ff",
}

# glifo, elemento, modalidade, regente
SIGNOS = {
    "Áries":       ("♈", "Fogo · cardinal · Marte"),
    "Touro":       ("♉", "Terra · fixo · Vênus"),
    "Gêmeos":      ("♊", "Ar · mutável · Mercúrio"),
    "Câncer":      ("♋", "Água · cardinal · Lua"),
    "Leão":        ("♌", "Fogo · fixo · Sol"),
    "Virgem":      ("♍", "Terra · mutável · Mercúrio"),
    "Libra":       ("♎", "Ar · cardinal · Vênus"),
    "Escorpião":   ("♏", "Água · fixo · Plutão"),
    "Sagitário":   ("♐", "Fogo · mutável · Júpiter"),
    "Capricórnio": ("♑", "Terra · cardinal · Saturno"),
    "Aquário":     ("♒", "Ar · fixo · Urano"),
    "Peixes":      ("♓", "Água · mutável · Netuno"),
}


def tamanho_inicial(texto: str) -> int:
    """Chute de corpo da frase pelo numero de caracteres."""
    n = len(texto)
    if n <= 48:
        return 94
    if n <= 58:
        return 88
    if n <= 70:
        return 82
    if n <= 86:
        return 78
    return 72


def slug(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sem_acento.lower()).strip("-")


def escapar(texto: str) -> str:
    return (
        texto.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def frase_html(frase: str) -> str:
    """Troca {trecho} por um span em ouro, escapando o resto."""
    partes = []
    for pedaco in re.split(r"(\{[^}]*\})", frase):
        if pedaco.startswith("{") and pedaco.endswith("}"):
            partes.append(
                f'<span style="color:{COR["ouro"]}">{escapar(pedaco[1:-1])}</span>'
            )
        else:
            partes.append(escapar(pedaco))
    return "".join(partes)


def montar_html(tema: str, signo: str, glifo: str, dados: str,
                frase: str, corpo: int) -> str:
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<style>
  @font-face {{ font-family:'Fraunces'; src:url('{(FONTES/"Fraunces.ttf").as_uri()}'); font-weight:100 900; }}
  @font-face {{ font-family:'Instrument Sans'; src:url('{(FONTES/"InstrumentSans.ttf").as_uri()}'); font-weight:100 900; }}
  @font-face {{ font-family:'Spline Sans Mono'; src:url('{(FONTES/"SplineSansMono.ttf").as_uri()}'); font-weight:100 900; }}
  @font-face {{ font-family:'Zodiaco'; src:url('{(FONTES/"NotoSansSymbols2.ttf").as_uri()}'); }}
  html,body {{ margin:0; padding:0; background:{COR["surface_100"]}; }}
  #card {{
    width:{LARGURA}px; height:{ALTURA}px; box-sizing:border-box; padding:88px;
    background:{COR["surface_100"]}; display:flex; flex-direction:column; align-items:center;
  }}
  #selo {{
    align-self:center; padding:11px 26px; border:1px solid {COR["hairline_strong"]};
    border-radius:999px; font-family:'Instrument Sans'; font-size:20px; line-height:26px;
    font-weight:500; letter-spacing:0.04em; color:{COR["ink_muted"]};
  }}
  #centro {{
    flex-grow:1; align-self:stretch; display:flex; flex-direction:column;
    justify-content:center; align-items:center; min-height:0;
  }}
  #glifo {{
    font-family:'Zodiaco'; font-size:172px; line-height:180px; color:{COR["ouro"]};
    font-variant-emoji:text;
  }}
  #signo {{ margin-top:14px; font-family:'Fraunces'; font-size:58px; line-height:62px; color:{COR["ink"]}; }}
  #dados {{
    margin-top:14px; font-family:'Spline Sans Mono'; font-size:20px; line-height:26px;
    letter-spacing:0.04em; color:{COR["ink_muted"]};
  }}
  #risco {{ margin-top:36px; width:96px; height:1px; background:{COR["hairline_strong"]}; }}
  h1 {{
    margin:36px 0 0 0; text-align:center; font-family:'Fraunces'; font-size:{corpo}px;
    line-height:{round(corpo * 1.08)}px; font-weight:400; letter-spacing:-0.015em; color:{COR["ink"]};
  }}
  #rodape {{ align-self:stretch; display:flex; flex-direction:column; gap:26px; }}
  #divisor {{ height:1px; background:{COR["hairline"]}; }}
  #assinatura {{ display:flex; justify-content:space-between; align-items:baseline; gap:24px; }}
  #conta {{ font-family:'Fraunces'; font-size:34px; line-height:38px; color:{COR["ink"]}; }}
  #credito {{ font-family:'Instrument Sans'; font-size:19px; line-height:26px; color:{COR["ink_muted"]}; }}
</style></head><body>
<div id="card">
  <div id="selo">{escapar(tema)}</div>
  <div id="centro">
    <div id="glifo">{glifo}︎</div>
    <div id="signo">{escapar(signo)}</div>
    <div id="dados">{escapar(dados)}</div>
    <div id="risco"></div>
    <h1>{frase_html(frase)}</h1>
  </div>
  <div id="rodape">
    <div id="divisor"></div>
    <div id="assinatura">
      <div id="conta">Meu signo me odeia</div>
      <div id="credito">feito no <span style="color:{COR["ouro"]}">Decano</span></div>
    </div>
  </div>
</div>
</body></html>"""


MEDIR = """() => {
  const h1 = document.querySelector('h1').getBoundingClientRect();
  const rodape = document.getElementById('rodape').getBoundingClientRect();
  const glifo = document.getElementById('glifo').getBoundingClientRect();
  const selo = document.getElementById('selo').getBoundingClientRect();
  return { abaixo: rodape.top - h1.bottom, acima: glifo.top - selo.bottom };
}"""


def gerar(entradas, destino: Path) -> list[Path]:
    """destino = raiz do repositorio; cada entrada diz seu proprio 'arquivo'."""
    temporario = destino / "_card.html"
    feitos = []

    with sync_playwright() as p:
        navegador = p.chromium.launch()
        pagina = navegador.new_page(
            viewport={"width": LARGURA, "height": ALTURA}, device_scale_factor=1
        )

        for i, item in enumerate(entradas, start=1):
            tema = item["tema"]
            signo = item["signo"]
            if signo not in SIGNOS:
                raise SystemExit(f"Signo desconhecido: {signo}")
            glifo, dados = SIGNOS[signo]
            frase = item["frase"]
            limpa = re.sub(r"[{}]", "", frase)
            corpo = int(item.get("tamanho") or tamanho_inicial(limpa))

            # Renderiza e encolhe a frase ate sobrar folga sobre o rodape.
            while True:
                temporario.write_text(
                    montar_html(tema, signo, glifo, dados, frase, corpo),
                    encoding="utf-8",
                )
                pagina.goto(temporario.as_uri())
                medida = pagina.evaluate(MEDIR)
                if medida["abaixo"] >= MARGEM_MINIMA or corpo <= TAMANHO_MINIMO:
                    break
                corpo -= 4

            caminho = destino / item.get(
                "arquivo", f"cards/{i:03d}-{slug(tema)}-{slug(signo)}.png"
            )
            caminho.parent.mkdir(parents=True, exist_ok=True)
            pagina.locator("#card").screenshot(path=str(caminho))
            feitos.append(caminho)
            print(f"{caminho.name}  frase {corpo}px  folga {round(medida['abaixo'])}px")

        navegador.close()

    temporario.unlink(missing_ok=True)
    return feitos


def main() -> None:
    """Gera os cards da fila que ainda nao existem em cards/."""
    from comum import CARDS, RAIZ, ler_fila

    fila = ler_fila()
    faltam = [i for i in fila if not (RAIZ / i["arquivo"]).exists()]
    if not faltam:
        print("Todos os cards da fila ja existem.")
        return

    CARDS.mkdir(parents=True, exist_ok=True)
    gerar(faltam, RAIZ)
    print(f"\n{len(faltam)} cards gerados.")


if __name__ == "__main__":
    main()
