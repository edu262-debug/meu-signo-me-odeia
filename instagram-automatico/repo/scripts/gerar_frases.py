#!/usr/bin/env python3
"""
Abastece a fila com os proximos posts: carrosseis tematicos e cards soltos.

Um carrossel leva um tema e os doze signos falando dele, montado em capa,
seis slides de dois signos e um slide de chamada. Um card solto leva um
signo so. Tudo ancorado no ceu do dia, e tudo passa pelo filtro de tom.

Precisa de ANTHROPIC_API_KEY no ambiente.
"""

import json
import os
import random
import re
import sys
from datetime import datetime

import anthropic

from ceu import resumo, resumo_semana
from comum import (
    EDITORIAL,
    gravar_fila,
    ler_config,
    ler_fila,
    pendentes,
    proximas_vagas,
    slug,
    ultimo_horario,
)
from filtro_tom import abertura, reprovar

SIGNOS = [
    "Áries", "Touro", "Gêmeos", "Câncer", "Leão", "Virgem", "Libra",
    "Escorpião", "Sagitário", "Capricórnio", "Aquário", "Peixes",
]

DIA_PT = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
TENTATIVAS = 3


def pedir(cliente, modelo: str, prompt: str) -> list | dict | None:
    resposta = cliente.messages.create(
        model=modelo, max_tokens=4000, messages=[{"role": "user", "content": prompt}]
    )
    texto = resposta.content[0].text.strip()
    bloco = re.search(r"[\[{].*[\]}]", texto, re.S)
    if not bloco:
        return None
    try:
        return json.loads(bloco.group(0))
    except json.JSONDecodeError:
        return None


def pedir_carrossel(cliente, modelo: str, editorial: str, tema: str,
                    ceu: str, evitar: list[str]) -> dict | None:
    evitar_txt = ""
    if evitar:
        evitar_txt = "\n\nNao repita a ideia nem a abertura destas, ja publicadas:\n" + \
                     "\n".join(f"- {f}" for f in evitar[-20:])

    prompt = f"""{editorial}

Monte um carrossel sobre **{tema}**, com os doze signos.

O céu DESTA SEMANA (vale de segunda a domingo): {ceu}
Cada frase é uma DICA DA SEMANA para o signo: diz o que fazer ou não fazer
nesta semana, com a alfinetada no fecho. Use o céu como gancho sempre que
combinar com o signo (ex.: "Lua cheia em Libra: ..."); quando não combinar,
a frase ainda é uma ordem com cara de piada sobre o tema. Nunca descreva só
uma cena. Nada de "hoje" nem de Lua do dia: o post é lido ao longo da semana
inteira.{evitar_txt}

Devolva SO um objeto JSON:
{{"gancho": "...", "legenda": "...", "frases": {{"Áries": "...", "Touro": "...", ...}}}}

- gancho: uma linha curta para a capa, no tom da conta, sem marcação em chaves.
- frases: uma por signo, os doze, cada uma com uma marcação {{em chaves}} no fecho.
  Cada uma ocupa um slide inteiro, então pode ir até 90 caracteres.
- legenda: uma linha para o post, que não repete nenhuma frase, com chamada
  curta para o Decano."""
    return pedir(cliente, modelo, prompt)


def pedir_unicos(cliente, modelo: str, editorial: str,
                 pedidos: list[dict], evitar: list[str]) -> list | None:
    blocos = "\n".join(
        f"- {p['data_br']} ({p['dia_semana']}) | tema: {p['tema']} | signo: {p['signo']}\n"
        f"  céu desse dia: {p['ceu']}"
        for p in pedidos
    )
    evitar_txt = ""
    if evitar:
        evitar_txt = "\n\nNao repita a ideia nem a abertura destas:\n" + \
                     "\n".join(f"- {f}" for f in evitar[-20:])

    prompt = f"""{editorial}

Escreva a dica de cada dia abaixo, usando o céu informado como gancho.
A frase fala com quem é do signo do card, sem escrever o nome do signo.

{blocos}{evitar_txt}

Devolva SO um array JSON, na mesma ordem:
[{{"data": "DD/MM", "frase": "...", "legenda": "..."}}]"""
    return pedir(cliente, modelo, prompt)


def montar_slides(frases: dict, signos: list[str]) -> list[dict]:
    """Capa, um slide por signo e a chamada. Um signo por slide e o que
    faz a pessoa mandar o proprio para o story."""
    slides = [{"tipo": "capa"}]
    for signo in signos:
        slides.append({"tipo": "signo", "signo": signo, "frase": frases[signo].strip()})
    slides.append({"tipo": "chamada"})
    return slides


def semana_de(data) -> tuple:
    """(segunda, domingo 23:59) da semana da data."""
    from datetime import timedelta
    segunda = data - timedelta(days=data.weekday())
    segunda = segunda.replace(hour=0, minute=0, second=0, microsecond=0)
    fim = segunda + timedelta(days=6, hours=23, minutes=59)
    return segunda, fim


def main() -> None:
    config = ler_config()
    fila = ler_fila()
    faltam = config["fila_minima"] - len(pendentes(fila))
    if faltam <= 0:
        print(f"Fila com {len(pendentes(fila))} itens pendentes. Nada a fazer.")
        return

    # So exige a chave quando a fila de fato precisa de frases novas.
    chave = os.environ.get("ANTHROPIC_API_KEY")
    if not chave:
        sys.exit("Fila abaixo do minimo e falta ANTHROPIC_API_KEY no ambiente.")

    # Cada vaga de carrossel rende duas partes (12h e 19h do mesmo dia).
    vagas = proximas_vagas(config, max(1, (faltam + 1) // 2), ultimo_horario(fila, config))
    editorial = EDITORIAL.read_text(encoding="utf-8")
    cliente = anthropic.Anthropic(api_key=chave)

    ja_usados = []
    for i in fila:
        if i.get("slides"):
            ja_usados += [s["frase"] for s in i["slides"] if s.get("frase")]
        elif i.get("frase"):
            ja_usados.append(i["frase"])

    # Nao repete o tema do carrossel mais recente.
    temas_recentes = [i["tema"] for i in fila if i.get("slides")][-2:]
    disponiveis = [t for t in config["temas"] if t not in temas_recentes] or config["temas"]

    novos = []
    proximo = len(fila) + 1
    # Um tema por vaga de carrossel: a parte 1 leva Aries a Virgem, a parte 2
    # leva Libra a Peixes, as duas no mesmo dia.
    por_semana: dict = {}

    for data, tipo in vagas:
        segunda, fim_semana = semana_de(data)

        if tipo == "carrossel":
            chave = data.date()
            if chave not in por_semana:
                tema = disponiveis[len(por_semana) % len(disponiveis)]
                ceu = resumo_semana(segunda.date())
                dados = None
                for tentativa in range(1, TENTATIVAS + 1):
                    bruto = pedir_carrossel(cliente, config["modelo"], editorial,
                                            tema, ceu, ja_usados)
                    if not bruto or "frases" not in bruto:
                        print(f"  {tema}: resposta ilegivel (tentativa {tentativa})")
                        continue
                    frases = bruto["frases"]
                    falta = [x for x in SIGNOS if x not in frases]
                    if falta:
                        print(f"  {tema}: faltaram {', '.join(falta)}")
                        continue
                    ruins = [(x, reprovar(frases[x])) for x in SIGNOS if reprovar(frases[x])]
                    if ruins:
                        for x, motivo in ruins[:4]:
                            print(f"  reprovada {x}: {motivo}")
                        continue
                    dados = bruto
                    break
                if not dados:
                    print(f"  {tema}: desisti apos {TENTATIVAS} tentativas.")
                    continue
                por_semana[chave] = {"tema": tema, "ceu": ceu,
                                     "frases": dados["frases"], "parte": 0,
                                     "gancho": dados.get("gancho", "").strip(),
                                     "legenda": dados.get("legenda", "").strip()}
                ja_usados += list(dados["frases"].values())

            lote = por_semana[chave]
            # As duas partes saem no mesmo dia: Aries a Virgem as 12h, Libra a
            # Peixes as 19h. O robo so publica o item mais recente que venceu,
            # entao as partes precisam de horas diferentes.
            for parte, metade, hora in ((1, SIGNOS[:6], 12), (2, SIGNOS[6:], 19)):
                slides = montar_slides(lote["frases"], metade)
                gancho = lote["gancho"] if parte == 1 else f"{lote['gancho']} · parte 2"
                horario = data.replace(hour=hora, minute=0, second=0, microsecond=0)
                legenda = lote["legenda"]
                novos.append({
                    "tipo": "carrossel", "tema": lote["tema"], "parte": parte,
                    "gancho": gancho, "legenda": legenda, "ceu": lote["ceu"],
                    "quando": horario.isoformat(), "valido_ate": fim_semana.isoformat(),
                    "slides": slides,
                    "arquivos": [f"cards/{proximo:03d}-{slug(lote['tema'])}-p{parte}-{n:02d}.png"
                                 for n in range(1, len(slides) + 1)],
                    "publicado": False,
                })
                proximo += 1
                print(f"  {data:%d/%m} {hora}h carrossel {lote['tema']} parte {parte}: "
                      f"{metade[0]} a {metade[-1]}")

        else:
            tema = random.choice(config["temas"])
            signo = random.choice(SIGNOS)
            ceu = resumo(data.date())
            pedido = [{
                "data_br": f"{data:%d/%m}", "dia_semana": DIA_PT[data.weekday()],
                "tema": tema, "signo": signo, "ceu": ceu,
            }]
            item = None
            for tentativa in range(1, TENTATIVAS + 1):
                bruto = pedir_unicos(cliente, config["modelo"], editorial, pedido, ja_usados)
                if not bruto:
                    continue
                frase = (bruto[0].get("frase") or "").strip()
                motivo = reprovar(frase, [abertura(f) for f in ja_usados[-10:]])
                if motivo:
                    print(f"  reprovada ({signo}): {motivo}")
                    continue
                item = {
                    "tipo": "unico", "tema": tema, "signo": signo, "frase": frase,
                    "legenda": (bruto[0].get("legenda") or "").strip(),
                    "ceu": ceu, "quando": data.isoformat(),
                    # Card solto fala do dia: vale so ate o fim daquele dia.
                    "valido_ate": data.replace(hour=23, minute=59).isoformat(),
                    "arquivo": f"cards/{proximo:03d}-{slug(tema)}-{slug(signo)}.png",
                    "publicado": False,
                }
                ja_usados.append(frase)
                break
            if not item:
                print(f"  {data:%d/%m}: nenhuma frase passou no filtro.")
                continue
            novos.append(item)
            proximo += 1
            print(f"  {data:%d/%m} card de {signo} / {tema}")

    if not novos:
        sys.exit("Nada foi aprovado. Fila intacta.")

    fila += novos
    gravar_fila(fila)
    print(f"\n{len(novos)} posts novos na fila.")
    print(f"Proximo: {datetime.fromisoformat(novos[0]['quando']):%d/%m %H:%M}")


if __name__ == "__main__":
    main()
