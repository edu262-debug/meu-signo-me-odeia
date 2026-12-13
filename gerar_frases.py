#!/usr/bin/env python3
"""
Abastece a fila com as dicas da proxima semana.

Para cada data de publicacao, calcula o ceu daquele dia (Lua, fase,
retrogrados, ingressos) e pede uma frase ancorada nele. Passa tudo pelo
filtro de tom e descarta o que nao esta no registro da conta.

Precisa de ANTHROPIC_API_KEY no ambiente.
"""

import json
import os
import random
import re
import sys
from datetime import date, datetime

import anthropic

from ceu import resumo
from comum import (
    EDITORIAL,
    agora,
    gravar_fila,
    ler_config,
    ler_fila,
    pendentes,
    proximos_horarios,
    slug,
    ultimo_horario,
)
from filtro_tom import abertura, reprovar

SIGNOS = [
    "Áries", "Touro", "Gêmeos", "Câncer", "Leão", "Virgem", "Libra",
    "Escorpião", "Sagitário", "Capricórnio", "Aquário", "Peixes",
]

TENTATIVAS = 3
DIA_PT = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


def montar_pedidos(config: dict, datas: list[datetime],
                   signos_recentes: list[str]) -> list[dict]:
    """Um pedido por data: tema, signo e o ceu daquele dia."""
    # Nao repete signo dentro da semana nem logo depois da semana passada.
    disponiveis = [s for s in SIGNOS if s not in signos_recentes[-6:]] or SIGNOS[:]
    random.shuffle(disponiveis)

    pedidos = []
    for i, data in enumerate(datas):
        dia = data.date()
        pedidos.append(
            {
                "quando": data,
                "data_br": f"{dia:%d/%m}",
                "dia_semana": DIA_PT[data.weekday()],
                "ceu": resumo(dia),
                "tema": config["temas"][i % len(config["temas"])],
                "signo": disponiveis[i % len(disponiveis)],
            }
        )
    return pedidos


def pedir(cliente, modelo: str, editorial: str, pedidos: list[dict],
          evitar: list[str]) -> list[dict]:
    blocos = []
    for p in pedidos:
        blocos.append(
            f"- {p['data_br']} ({p['dia_semana']}) | tema: {p['tema']} | "
            f"signo do card: {p['signo']}\n  céu desse dia: {p['ceu']}"
        )
    lista = "\n".join(blocos)

    evitar_txt = ""
    if evitar:
        amostra = "\n".join(f"- {f}" for f in evitar[-25:])
        evitar_txt = (
            "\n\nJa foram publicadas ou estao na fila. Nao repita a ideia, a "
            f"estrutura nem a abertura destas:\n{amostra}"
        )

    prompt = f"""{editorial}

Escreva a dica de cada dia abaixo. Use o céu informado para aquele dia como
gancho — é ele que torna a frase daquela semana e não de qualquer semana.
A frase fala com quem é do signo do card, sem escrever o nome do signo.

{lista}{evitar_txt}

Devolva SO um array JSON, sem texto em volta, na mesma ordem da lista:
[{{"data": "DD/MM", "tema": "...", "signo": "...", "frase": "...", "legenda": "..."}}]

A frase leva uma marcacao em chaves no fecho. A legenda e uma linha curta
para o post, que nao repete a frase, com uma chamada curta para o Decano."""

    resposta = cliente.messages.create(
        model=modelo,
        max_tokens=3000,
        messages=[{"role": "user", "content": prompt}],
    )
    texto = resposta.content[0].text.strip()
    bloco = re.search(r"\[.*\]", texto, re.S)
    if not bloco:
        return []
    try:
        return json.loads(bloco.group(0))
    except json.JSONDecodeError:
        return []


def main() -> None:
    config = ler_config()
    chave = os.environ.get("ANTHROPIC_API_KEY")
    if not chave:
        sys.exit("Falta ANTHROPIC_API_KEY no ambiente.")

    fila = ler_fila()
    por_agendar = config["fila_minima"] - len(pendentes(fila))
    if por_agendar <= 0:
        print(f"Fila com {len(pendentes(fila))} itens pendentes. Nada a fazer.")
        return

    datas = proximos_horarios(config, por_agendar, ultimo_horario(fila, config))
    editorial = EDITORIAL.read_text(encoding="utf-8")
    cliente = anthropic.Anthropic(api_key=chave)

    ja_usados = [i["frase"] for i in fila]
    signos_recentes = [i.get("signo", "") for i in fila]
    aberturas = [abertura(f) for f in ja_usados[-20:]]

    pedidos = montar_pedidos(config, datas, signos_recentes)
    print("Céu da semana:")
    for p in pedidos:
        print(f"  {p['data_br']} {p['dia_semana']:<8} {p['ceu']}")
    print()

    aprovadas: list[dict] = []
    pendentes_pedidos = pedidos[:]

    for tentativa in range(1, TENTATIVAS + 1):
        if not pendentes_pedidos:
            break
        lote = pedir(cliente, config["modelo"], editorial, pendentes_pedidos,
                     ja_usados + [a["frase"] for a in aprovadas])
        if not lote:
            print(f"Tentativa {tentativa}: resposta vazia ou ilegivel.")
            continue

        sobraram = []
        for pedido, item in zip(pendentes_pedidos, lote):
            frase = (item.get("frase") or "").strip()
            motivo = reprovar(frase, aberturas)
            if motivo:
                print(f"  reprovada ({pedido['data_br']}): {frase[:55]!r} — {motivo}")
                sobraram.append(pedido)
                continue
            aprovadas.append(
                {
                    "tema": pedido["tema"],
                    "signo": pedido["signo"],
                    "frase": frase,
                    "legenda": (item.get("legenda") or "").strip(),
                    "ceu": pedido["ceu"],
                    "quando": pedido["quando"].isoformat(),
                }
            )
            aberturas.append(abertura(frase))

        pendentes_pedidos = sobraram
        print(f"Tentativa {tentativa}: {len(aprovadas)}/{len(pedidos)} aprovadas.")

    if not aprovadas:
        sys.exit("Nenhuma frase passou no filtro. Fila intacta.")

    aprovadas.sort(key=lambda a: a["quando"])
    inicio = len(fila) + 1
    for i, item in enumerate(aprovadas, start=inicio):
        item["arquivo"] = f"cards/{i:03d}-{slug(item['tema'])}-{slug(item['signo'])}.png"
        item["publicado"] = False
        fila.append(item)

    gravar_fila(fila)
    print(f"\n{len(aprovadas)} dicas na fila.")
    print(f"Primeira: {datetime.fromisoformat(aprovadas[0]['quando']):%d/%m %H:%M}")
    print(f"Ultima:   {datetime.fromisoformat(aprovadas[-1]['quando']):%d/%m %H:%M}")


if __name__ == "__main__":
    main()
