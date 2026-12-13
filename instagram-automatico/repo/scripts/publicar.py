#!/usr/bin/env python3
"""
Publica no Instagram os itens da fila cuja hora ja chegou.

A Graph API nao aceita upload direto: ela busca a imagem por URL. Por isso os
cards ficam no proprio repositorio e sao servidos por raw.githubusercontent.

Precisa de IG_USER_ID e IG_ACCESS_TOKEN no ambiente.
Com PUBLICAR_DE_VERDADE=0 ele faz tudo menos chamar a API (ensaio).
"""

import os
import sys
import time
from datetime import datetime

import requests

from comum import RAIZ, agora, gravar_fila, ler_config, ler_fila

API = "https://graph.facebook.com/v21.0"
ESPERA_MAXIMA = 60  # segundos aguardando o container ficar pronto


def url_publica(config: dict, arquivo: str) -> str:
    prefixo = config.get("caminho_no_repo", "").strip("/")
    caminho = f"{prefixo}/{arquivo}" if prefixo else arquivo
    return (
        f"https://raw.githubusercontent.com/{config['usuario_github']}"
        f"/{config['repositorio_github']}/{config['branch']}/{caminho}"
    )


def criar_container(ig_id: str, token: str, imagem: str, legenda: str) -> str:
    r = requests.post(
        f"{API}/{ig_id}/media",
        data={"image_url": imagem, "caption": legenda, "access_token": token},
        timeout=60,
    )
    r.raise_for_status()
    return r.json()["id"]


def esperar(container: str, token: str) -> None:
    """A Graph API precisa baixar e processar a imagem antes de publicar."""
    limite = time.time() + ESPERA_MAXIMA
    while time.time() < limite:
        r = requests.get(
            f"{API}/{container}",
            params={"fields": "status_code", "access_token": token},
            timeout=30,
        )
        r.raise_for_status()
        estado = r.json().get("status_code")
        if estado == "FINISHED":
            return
        if estado == "ERROR":
            raise RuntimeError("o Instagram recusou a imagem")
        time.sleep(4)
    raise RuntimeError("o container nao ficou pronto a tempo")


def publicar_container(ig_id: str, token: str, container: str) -> str:
    r = requests.post(
        f"{API}/{ig_id}/media_publish",
        data={"creation_id": container, "access_token": token},
        timeout=60,
    )
    r.raise_for_status()
    return r.json()["id"]


def main() -> None:
    config = ler_config()
    fila = ler_fila()
    de_verdade = os.environ.get("PUBLICAR_DE_VERDADE", "1") != "0"

    ig_id = os.environ.get("IG_USER_ID")
    token = os.environ.get("IG_ACCESS_TOKEN")
    if de_verdade and not (ig_id and token):
        sys.exit("Faltam IG_USER_ID e IG_ACCESS_TOKEN no ambiente.")

    momento = agora(config)
    na_hora = [
        i
        for i in fila
        if not i.get("publicado")
        and datetime.fromisoformat(i["quando"]) <= momento
    ]

    if not na_hora:
        print("Nada para publicar agora.")
        return

    # Se varios venceram (o agendador ficou fora do ar), publica so o mais
    # recente e reagenda o resto: enfileirar posts de uma vez queima alcance.
    na_hora.sort(key=lambda i: i["quando"])
    atrasados, item = na_hora[:-1], na_hora[-1]
    for velho in atrasados:
        print(f"pulado por atraso: {velho['arquivo']}")
        velho["publicado"] = True
        velho["resultado"] = "pulado (atraso)"

    caminho = RAIZ / item["arquivo"]
    if not caminho.exists():
        sys.exit(f"O card {item['arquivo']} nao existe. Rode gerar_cards.py antes.")

    imagem = url_publica(config, item["arquivo"])
    legenda = item.get("legenda") or ""
    print(f"publicando {item['arquivo']}")
    print(f"  imagem: {imagem}")

    if not de_verdade:
        print("  ensaio: nada foi enviado ao Instagram")
        return

    try:
        container = criar_container(ig_id, token, imagem, legenda)
        esperar(container, token)
        post = publicar_container(ig_id, token, container)
    except Exception as erro:  # noqa: BLE001 - queremos registrar qualquer falha
        item["erro"] = str(erro)[:300]
        gravar_fila(fila)
        sys.exit(f"Falhou: {erro}")

    item["publicado"] = True
    item["resultado"] = post
    item["publicado_em"] = momento.isoformat()
    item.pop("erro", None)
    gravar_fila(fila)
    print(f"  publicado: {post}")


if __name__ == "__main__":
    main()
