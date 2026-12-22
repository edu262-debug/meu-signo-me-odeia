#!/usr/bin/env python3
"""
Desenha os cards da fila: carrosseis e posts soltos.

Um item da fila com "slides" vira um carrossel (uma imagem por slide); um
item com "frase" vira um card unico. Os PNGs saem em 1080x1350.

    python3 scripts/gerar_cards.py
"""

import re
import sys
import unicodedata
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parent.parent
FONTES = RAIZ / "fonts"

LARGURA, ALTURA = 1080, 1350
MARGEM_MINIMA = 26
TAMANHO_MINIMO = 34

COR = {
    "fundo": "#0d101a",
    "hairline": "#2b3243",
    "hairline_strong": "#5d6885",
    "ink": "#f0ece4",
    "ink_muted": "#a2abc0",
    "ouro": "#e4bb72",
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

ORDEM = list(SIGNOS)

# Mude este texto quando o desenho dos cards mudar: na proxima execucao, todos
# os cards ainda nao publicados sao redesenhados, mesmo que o PNG ja exista.
VERSAO_LAYOUT = "2-data-no-selo"


MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
DIAS_ABREV = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def rotulo_data(item: dict) -> str:
    """A data a que a leitura se refere: a semana (carrossel) ou o dia (card solto)."""
    from datetime import datetime, timedelta
    quando = datetime.fromisoformat(item["quando"])
    if item.get("slides"):
        fim = datetime.fromisoformat(item["valido_ate"]) if item.get("valido_ate") else quando
        ini = fim - timedelta(days=6)
        if ini.month == fim.month:
            return f"{ini.day} a {fim.day} {MESES[fim.month - 1]}"
        return f"{ini.day} {MESES[ini.month - 1]} a {fim.day} {MESES[fim.month - 1]}"
    return f"{DIAS_ABREV[quando.weekday()]}, {quando.day} {MESES[quando.month - 1]}"


def slug(texto: str) -> str:
    sem = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sem.lower()).strip("-")


def escapar(texto: str) -> str:
    return texto.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def frase_html(frase: str) -> str:
    partes = []
    for p in re.split(r"(\{[^}]*\})", frase):
        if p.startswith("{") and p.endswith("}"):
            partes.append(f'<span style="color:{COR["ouro"]}">{escapar(p[1:-1])}</span>')
        else:
            partes.append(escapar(p))
    return "".join(partes)


CABECA = f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<style>
  @font-face {{ font-family:'Fraunces'; src:url('{(FONTES/"Fraunces.ttf").as_uri()}'); font-weight:100 900; }}
  @font-face {{ font-family:'Instrument Sans'; src:url('{(FONTES/"InstrumentSans.ttf").as_uri()}'); font-weight:100 900; }}
  @font-face {{ font-family:'Spline Sans Mono'; src:url('{(FONTES/"SplineSansMono.ttf").as_uri()}'); font-weight:100 900; }}
  @font-face {{ font-family:'Zodiaco'; src:url('{(FONTES/"NotoSansSymbols2.ttf").as_uri()}'); }}
  html,body {{ margin:0; padding:0; background:{COR["fundo"]}; }}
  #card {{
    width:{LARGURA}px; height:{ALTURA}px; box-sizing:border-box;
    background:{COR["fundo"]}; display:flex; flex-direction:column; align-items:center;
  }}
  .glifo {{ font-family:'Zodiaco'; color:{COR["ouro"]}; font-variant-emoji:text; }}
  .selo {{
    align-self:center; padding:14px 34px; border:1px solid {COR["hairline_strong"]};
    border-radius:999px; font-family:'Instrument Sans'; font-size:28px; line-height:34px;
    font-weight:500; letter-spacing:0.03em; color:{COR["ink"]};
  }}
  .dados {{
    font-family:'Spline Sans Mono'; font-size:17px; line-height:22px;
    letter-spacing:0.04em; color:{COR["ink_muted"]};
  }}
  #rodape {{ align-self:stretch; display:flex; flex-direction:column; gap:22px; }}
  #divisor {{ height:1px; background:{COR["hairline"]}; }}
  #assinatura {{ display:flex; justify-content:space-between; align-items:baseline; gap:24px; }}
  #conta {{ font-family:'Fraunces'; font-size:32px; line-height:36px; color:{COR["ink"]}; }}
  #credito {{ font-family:'Instrument Sans'; font-size:18px; line-height:24px; color:{COR["ink_muted"]}; }}
</style></head><body>"""

RODAPE = f"""
  <div id="rodape">
    <div id="divisor"></div>
    <div id="assinatura">
      <div id="conta">Meu signo me odeia</div>
      <div id="credito">feito no <span style="color:{COR['ouro']}">Decano</span></div>
    </div>
  </div>"""


def html_unico(tema: str, signo: str, frase: str, corpo: int) -> str:
    glifo, dados = SIGNOS[signo]
    return f"""{CABECA}
<div id="card" style="padding:88px">
  <div class="selo">{escapar(tema)}</div>
  <div style="flex-grow:1; align-self:stretch; display:flex; flex-direction:column;
              justify-content:center; align-items:center; min-height:0">
    <div class="glifo" style="font-size:172px; line-height:180px">{glifo}︎</div>
    <div style="margin-top:14px; font-family:'Fraunces'; font-size:58px; line-height:62px; color:{COR['ink']}">{escapar(signo)}</div>
    <div class="dados" style="margin-top:14px; font-size:20px">{escapar(dados)}</div>
    <div style="margin-top:36px; width:96px; height:1px; background:{COR['hairline_strong']}"></div>
    <h1 style="margin:36px 0 0 0; text-align:center; font-family:'Fraunces'; font-size:{corpo}px;
               line-height:{round(corpo*1.08)}px; font-weight:400; letter-spacing:-0.015em; color:{COR['ink']}">{frase_html(frase)}</h1>
  </div>{RODAPE}
</div></body></html>"""


def html_capa(tema: str, gancho: str, corpo: int, data: str = "") -> str:
    selo = f"Os 12 signos · {data}" if data else "Os 12 signos"
    return f"""{CABECA}
<div id="card" style="padding:88px">
  <div class="selo">{escapar(selo)}</div>
  <div style="flex-grow:1; align-self:stretch; display:flex; flex-direction:column;
              justify-content:center; align-items:center; min-height:0">
    <div style="font-family:'Fraunces'; font-size:132px; line-height:132px; color:{COR['ouro']};
                text-align:center; letter-spacing:-0.02em">{escapar(tema)}</div>
    <div style="margin-top:40px; width:96px; height:1px; background:{COR['hairline_strong']}"></div>
    <h1 style="margin:40px 0 0 0; text-align:center; font-family:'Fraunces'; font-size:{corpo}px;
               line-height:{round(corpo*1.1)}px; font-weight:400; color:{COR['ink']}">{frase_html(gancho)}</h1>
    <div class="dados" style="margin-top:48px">deslize &#8594;</div>
  </div>{RODAPE}
</div></body></html>"""


def bloco_signo(signo: str, frase: str, corpo: int) -> str:
    glifo, dados = SIGNOS[signo]
    return f"""
    <div style="display:flex; align-items:flex-start; gap:40px">
      <div style="flex-shrink:0; width:144px; text-align:center">
        <div class="glifo" style="font-size:132px; line-height:140px">{glifo}︎</div>
      </div>
      <div style="flex-grow:1; min-width:0">
        <div style="font-family:'Fraunces'; font-size:48px; line-height:52px; color:{COR['ink']}">{escapar(signo)}</div>
        <div class="dados" style="margin-top:8px; font-size:19px">{escapar(dados)}</div>
        <div style="margin-top:22px; font-family:'Fraunces'; font-size:{corpo}px;
                    line-height:{round(corpo*1.14)}px; color:{COR['ink']}">{frase_html(frase)}</div>
      </div>
    </div>"""


def html_dupla(tema: str, par: list[dict], corpo: int) -> str:
    blocos = f'<div style="height:1px; background:{COR["hairline"]}; margin:30px 0"></div>'.join(
        bloco_signo(s["signo"], s["frase"], corpo) for s in par
    )
    return f"""{CABECA}
<div id="card" style="padding:76px">
  <div class="selo">{escapar(tema)}</div>
  <div style="flex-grow:1; align-self:stretch; display:flex; flex-direction:column;
              justify-content:space-evenly; min-height:0">{blocos}
  </div>{RODAPE}
</div></body></html>"""


def html_chamada(tema: str) -> str:
    return f"""{CABECA}
<div id="card" style="padding:88px">
  <div class="selo">{escapar(tema)}</div>
  <div style="flex-grow:1; align-self:stretch; display:flex; flex-direction:column;
              justify-content:center; align-items:center; min-height:0">
    <h1 style="margin:0; text-align:center; font-family:'Fraunces'; font-size:86px; line-height:94px;
               font-weight:400; letter-spacing:-0.015em; color:{COR['ink']}">O Sol é só o <span style="color:{COR['ouro']}">começo</span>.</h1>
    <div style="margin-top:40px; width:96px; height:1px; background:{COR['hairline_strong']}"></div>
    <div style="margin-top:40px; text-align:center; font-family:'Instrument Sans'; font-size:30px;
                line-height:42px; color:{COR['ink_muted']}; max-width:760px">Lua, ascendente, casas e os números do seu nome. O mapa inteiro sai em um minuto no Decano.</div>
    <div style="margin-top:44px; font-family:'Fraunces'; font-size:40px; line-height:44px; color:{COR['ouro']}">link na bio</div>
  </div>{RODAPE}
</div></body></html>"""


MEDIR = """() => {
  const altura = (el) => {
    const cs = getComputedStyle(el);
    return el.offsetHeight + parseFloat(cs.marginTop) + parseFloat(cs.marginBottom);
  };
  const card = document.getElementById('card');
  const cs = getComputedStyle(card);
  const disponivel = card.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
  const filhos = [...card.children];
  const meio = filhos.find(f => f.id !== 'rodape' && !f.classList.contains('selo'));
  let usado = 0;
  for (const f of filhos) {
    // O bloco do meio estica por flex-grow, entao soma-se o conteudo real dele.
    if (f === meio) {
      for (const neto of f.children) usado += altura(neto);
    } else {
      usado += altura(f);
    }
  }
  return { sobra: disponivel - usado };
}"""


def desenhar(pagina, html_de, corpo_inicial: int, caminho: Path,
             so_medir: bool = False, corpo_fixo: int | None = None) -> int:
    """Renderiza encolhendo o corpo ate caber. Com so_medir, nao salva o PNG.

    Com corpo_fixo, usa esse corpo sem encolher: e assim que todos os slides
    de um mesmo carrossel saem com a mesma letra.
    """
    temporario = caminho.parent / "_slide.html"
    if corpo_fixo is not None:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        temporario.write_text(html_de(corpo_fixo), encoding="utf-8")
        pagina.goto(temporario.as_uri())
        pagina.locator("#card").screenshot(path=str(caminho))
        temporario.unlink(missing_ok=True)
        return corpo_fixo
    corpo = corpo_inicial
    while True:
        temporario.write_text(html_de(corpo), encoding="utf-8")
        pagina.goto(temporario.as_uri())
        medida = pagina.evaluate(MEDIR)
        if medida["sobra"] >= MARGEM_MINIMA or corpo <= TAMANHO_MINIMO:
            break
        corpo -= 3
    if not so_medir:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        pagina.locator("#card").screenshot(path=str(caminho))
    temporario.unlink(missing_ok=True)
    return corpo


def corpo_para(texto: str, teto: int, piso: int) -> int:
    n = len(re.sub(r"[{}]", "", texto))
    if n <= 45:
        return teto
    if n <= 65:
        return round((teto + piso) / 2)
    return piso


def main() -> None:
    from comum import ler_fila

    fila = ler_fila()
    pendentes = [i for i in fila if not i.get("publicado") and i.get("tipo") != "reel_avulso" and not i.get("manual")]
    if not pendentes:
        print("Nada pendente na fila.")
        return

    marcador = RAIZ / "cards" / ".layout"
    atual = marcador.read_text().strip() if marcador.exists() else ""
    refazer = atual != VERSAO_LAYOUT
    if refazer:
        print(f"Layout novo ({VERSAO_LAYOUT}): redesenhando os cards pendentes.")

    feitos = 0
    with sync_playwright() as p:
        navegador = p.chromium.launch()
        pagina = navegador.new_page(
            viewport={"width": LARGURA, "height": ALTURA}, device_scale_factor=1
        )

        for item in pendentes:
            tema = item["tema"]
            data = rotulo_data(item)
            tema_selo = f"{tema} · {data}"

            if item.get("slides"):
                # Primeiro descobre o maior corpo que serve para TODAS as duplas.
                de_signo = [s for s in item["slides"] if s["tipo"] == "signo"]
                comum = None
                if de_signo:
                    medidos = []
                    for slide in de_signo:
                        medidos.append(desenhar(
                            pagina,
                            lambda c, sl=slide: html_unico(tema_selo, sl["signo"], sl["frase"], c),
                            corpo_para(slide["frase"], 94, 72),
                            RAIZ / item["arquivos"][0], so_medir=True))
                    comum = min(medidos)
                    print(f"  corpo comum dos signos: {comum}px")

                for n, (slide, arquivo) in enumerate(zip(item["slides"], item["arquivos"]), 1):
                    caminho = RAIZ / arquivo
                    if caminho.exists() and not refazer:
                        continue
                    if slide["tipo"] == "capa":
                        html_de = lambda c, g=item.get("gancho", ""): html_capa(tema, g, c, data)
                        inicial = corpo_para(item.get("gancho", ""), 74, 56)
                    elif slide["tipo"] == "chamada":
                        html_de = lambda c: html_chamada(tema_selo)
                        inicial = 86
                    else:
                        html_de = lambda c, sl=slide: html_unico(tema_selo, sl["signo"], sl["frase"], c)
                        inicial = comum
                    usado = desenhar(pagina, html_de, inicial, caminho,
                                     corpo_fixo=comum if slide["tipo"] == "signo" else None)
                    print(f"{caminho.name}  {slide['tipo']}  {usado}px")
                    feitos += 1
            else:
                caminho = RAIZ / item["arquivo"]
                if caminho.exists() and not refazer:
                    continue
                html_de = lambda c, i=item: html_unico(tema_selo, i["signo"], i["frase"], c)
                usado = desenhar(pagina, html_de, corpo_para(item["frase"], 94, 72), caminho)
                print(f"{caminho.name}  unico  {usado}px")
                feitos += 1

        navegador.close()

    marcador.parent.mkdir(parents=True, exist_ok=True)
    marcador.write_text(VERSAO_LAYOUT + "\n")

    print(f"\n{feitos} imagens geradas." if feitos else "\nTudo ja estava desenhado.")

    # Reels dos carrosseis pendentes. Falhar aqui nunca derruba os cards.
    try:
        import gerar_reels
        gerar_reels.main()
    except Exception as erro:  # noqa: BLE001
        print(f"Reels: falhou ({erro}).")


if __name__ == "__main__":
    main()
