"""
Filtro de tom: reprova frase que nao esta no registro da conta.

Existe porque a publicacao e automatica e ninguem le antes de ir ao ar.
Cada regra veio de um erro real cometido durante a definicao do editorial.
"""

import re

LIMITE = 90

SIGNOS = [
    "áries", "aries", "touro", "gêmeos", "gemeos", "câncer", "cancer",
    "leão", "leao", "virgem", "libra", "escorpião", "escorpiao",
    "sagitário", "sagitario", "capricórnio", "capricornio", "aquário",
    "aquario", "peixes", "ariano", "taurino", "geminiano", "canceriano",
    "leonino", "virginiano", "libriano", "escorpiano", "sagitariano",
    "capricorniano", "aquariano", "pisciano",
]

PROIBIDAS = [
    "universo", "energia", "vibra", "vibração", "jornada", "processo",
    "merece", "cura", "abundância", "manifestar", "alinhamento do seu",
    "autoconhecimento", "espiritual",
]

# "espiritualidade" e piada aprovada; "espiritual" sozinho e misticismo solene.
EXCECOES = ["espiritualidade"]

ASTRO = re.compile(
    r"\b(lua|sol|mercúrio|mercurio|vênus|venus|marte|júpiter|jupiter|saturno|"
    r"urano|netuno|plutão|plutao|retrógrad\w*|retrograd\w*|eclipse|nova|cheia|"
    r"crescente|minguante|ascendente)\b"
)

EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E0-\U0001F1FF]"
)


def reprovar(frase: str, aberturas_recentes: list[str] | None = None) -> str | None:
    """Devolve o motivo da reprovacao, ou None se a frase passa."""
    aberturas_recentes = aberturas_recentes or []
    limpa = re.sub(r"[{}]", "", frase).strip()
    baixa = limpa.lower()

    if len(limpa) > LIMITE:
        return f"longa demais ({len(limpa)} caracteres)"

    marcas = re.findall(r"\{[^}]+\}", frase)
    if len(marcas) != 1:
        return f"precisa de exatamente uma marcacao em chaves (tem {len(marcas)})"

    if not frase.rstrip().endswith((".", "!", "?")) and not frase.rstrip().endswith("}"):
        return "sem pontuacao final"

    if "..." in frase or "…" in frase:
        return "reticencias"

    if EMOJI.search(frase):
        return "tem emoji"

    if "#" in frase:
        return "tem hashtag"

    # O nome de um signo so vale como posicao de um planeta ("Lua em Peixes").
    # Como vocativo e proibido: o signo ja esta grande no card.
    for s in SIGNOS:
        achado = re.search(rf"\b{re.escape(s)}\b", baixa)
        if not achado:
            continue
        antes = baixa[max(0, achado.start() - 40):achado.start()]
        if not re.search(r"\b(em|no|na|de|do|da)\s*$", antes) or not ASTRO.search(antes):
            return f"escreve o nome do signo ({s}) fora de um transito"

    for p in PROIBIDAS:
        if p in baixa and not any(e in baixa for e in EXCECOES if p in e):
            return f"palavra de autoajuda ou misticismo ({p})"

    # As alavancas: numero, fala coloquial, ou duas sentencas (timing de queda).
    tem_numero = bool(re.search(r"\d", limpa))
    tem_fala = bool(re.search(r"[\"“”]|\b(oi|ué|né|aí|tipo|cara|gente|vish|eita)\b", baixa))
    # Dois-pontos conta como quebra: "Mercurio retrogrado: nao faca X" tem
    # gancho e remate, que e a estrutura de queda do formato de dica.
    sentencas = len([s for s in re.split(r"[.!?:;]+", limpa) if s.strip()])
    tem_queda = sentencas >= 2

    if not (tem_numero or tem_fala or tem_queda):
        return "nao usa nenhuma alavanca (sem numero, sem fala, sem queda)"

    abertura = " ".join(baixa.split()[:3])
    if abertura in aberturas_recentes:
        return f"abertura repetida ({abertura})"

    return None


def abertura(frase: str) -> str:
    limpa = re.sub(r"[{}]", "", frase).strip().lower()
    return " ".join(limpa.split()[:3])
