#!/usr/bin/env python3
"""
Calcula o ceu de um dia: signo dos planetas, retrogradacoes, ingressos e
fase da lua. Usa a Swiss Ephemeris embutida, entao nao depende de internet
nem de servico de terceiro.

Rodando direto, imprime o ceu da semana:
    python3 scripts/ceu.py
    python3 scripts/ceu.py 2026-12-20
"""

import sys
from datetime import date, datetime, timedelta, timezone

import swisseph as swe

SIGNOS = [
    "Áries", "Touro", "Gêmeos", "Câncer", "Leão", "Virgem", "Libra",
    "Escorpião", "Sagitário", "Capricórnio", "Aquário", "Peixes",
]

PLANETAS = {
    swe.SUN: "Sol",
    swe.MOON: "Lua",
    swe.MERCURY: "Mercúrio",
    swe.VENUS: "Vênus",
    swe.MARS: "Marte",
    swe.JUPITER: "Júpiter",
    swe.SATURN: "Saturno",
    swe.URANUS: "Urano",
    swe.NEPTUNE: "Netuno",
    swe.PLUTO: "Plutão",
}

# A Lua anda rapido demais para "retrogradar"; o Sol nunca retrograda.
PODEM_RETROGRADAR = [p for p in PLANETAS if p not in (swe.SUN, swe.MOON)]

FASES = ["lua nova", "lua crescente", "lua cheia", "lua minguante"]


def _jd(momento: datetime) -> float:
    m = momento.astimezone(timezone.utc)
    return swe.julday(m.year, m.month, m.day, m.hour + m.minute / 60)


def posicao(planeta: int, momento: datetime) -> tuple[float, float]:
    """Longitude eclíptica e velocidade."""
    dados, _ = swe.calc_ut(_jd(momento), planeta)
    return dados[0], dados[3]


def signo(longitude: float) -> str:
    return SIGNOS[int(longitude // 30) % 12]


def fase_da_lua(momento: datetime) -> str:
    sol, _ = posicao(swe.SUN, momento)
    lua, _ = posicao(swe.MOON, momento)
    angulo = (lua - sol) % 360
    return FASES[int((angulo + 45) % 360 // 90)]


def fase_exata_hoje(dia: date) -> str | None:
    """Se uma das quatro fases cai neste dia, devolve o nome dela."""
    inicio = datetime(dia.year, dia.month, dia.day, tzinfo=timezone.utc)
    quadrantes = set()
    for hora in range(0, 25, 2):
        momento = inicio + timedelta(hours=hora)
        sol, _ = posicao(swe.SUN, momento)
        lua, _ = posicao(swe.MOON, momento)
        quadrantes.add(int(((lua - sol) % 360) // 90))
    if len(quadrantes) < 2:
        return None
    # Mudou de quadrante dentro do dia: uma fase exata aconteceu.
    momento = inicio + timedelta(hours=12)
    sol, _ = posicao(swe.SUN, momento)
    lua, _ = posicao(swe.MOON, momento)
    return FASES[int(((lua - sol) % 360) // 90)]


def eventos_do_dia(dia: date) -> list[str]:
    """Ingressos e mudancas de direcao que acontecem neste dia."""
    ontem = datetime(dia.year, dia.month, dia.day, 12, tzinfo=timezone.utc) - timedelta(days=1)
    hoje = datetime(dia.year, dia.month, dia.day, 12, tzinfo=timezone.utc)
    achados = []

    for planeta, nome in PLANETAS.items():
        antes, vel_antes = posicao(planeta, ontem)
        agora, vel_agora = posicao(planeta, hoje)
        if signo(antes) != signo(agora):
            achados.append(f"{nome} entra em {signo(agora)}")
        if planeta in PODEM_RETROGRADAR and (vel_antes < 0) != (vel_agora < 0):
            direcao = "fica retrógrado" if vel_agora < 0 else "fica direto"
            achados.append(f"{nome} {direcao} em {signo(agora)}")

    fase = fase_exata_hoje(dia)
    if fase:
        lua, _ = posicao(swe.MOON, hoje)
        achados.append(f"{fase} em {signo(lua)}")

    return achados


def retrogrados(momento: datetime) -> list[str]:
    saida = []
    for planeta in PODEM_RETROGRADAR:
        lon, vel = posicao(planeta, momento)
        if vel < 0:
            saida.append(f"{PLANETAS[planeta]} retrógrado em {signo(lon)}")
    return saida


def ceu_do_dia(dia: date) -> dict:
    momento = datetime(dia.year, dia.month, dia.day, 12, tzinfo=timezone.utc)
    lua, _ = posicao(swe.MOON, momento)
    sol, _ = posicao(swe.SUN, momento)
    return {
        "data": dia.isoformat(),
        "sol": signo(sol),
        "lua": signo(lua),
        "fase": fase_da_lua(momento),
        "retrogrados": retrogrados(momento),
        "eventos": eventos_do_dia(dia),
    }


def resumo(dia: date) -> str:
    """Uma frase de contexto para entrar no prompt."""
    c = ceu_do_dia(dia)
    partes = [f"Sol em {c['sol']}", f"Lua em {c['lua']} ({c['fase']})"]
    if c["retrogrados"]:
        partes.append("; ".join(c["retrogrados"]))
    if c["eventos"]:
        partes.append("hoje: " + "; ".join(c["eventos"]))
    return " · ".join(partes)


def resumo_semana(inicio: date) -> str:
    """O ceu que vale a semana inteira, para conteudo lido ao longo dela.

    Entram so fenomenos lentos: planetas retrogrados, mudancas de signo e as
    fases exatas. A Lua do dia fica de fora de proposito — ela muda a cada dois
    ou tres dias e envelheceria o post no meio da semana.
    """
    meio = datetime(inicio.year, inicio.month, inicio.day, 12, tzinfo=timezone.utc)
    sol, _ = posicao(swe.SUN, meio)
    partes = [f"Sol em {signo(sol)}"]

    retro = retrogrados(meio)
    if retro:
        partes.append("; ".join(retro))

    eventos = []
    for i in range(7):
        dia = inicio + timedelta(days=i)
        for e in eventos_do_dia(dia):
            # Ingresso da Lua muda a cada dois ou tres dias: fica fora do
            # resumo semanal. As fases exatas ficam, sao marcos da semana.
            if e.startswith("Lua entra em"):
                continue
            eventos.append(f"{dia:%d/%m}: {e}")
    if eventos:
        partes.append("na semana — " + "; ".join(eventos))
    else:
        partes.append("semana sem ingressos nem mudancas de direcao")

    return " · ".join(partes)


def main() -> None:
    inicio = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date.today()
    print(f"SEMANA  {resumo_semana(inicio)}\n")
    for i in range(7):
        dia = inicio + timedelta(days=i)
        print(f"{dia:%d/%m %a}  {resumo(dia)}")


if __name__ == "__main__":
    main()
