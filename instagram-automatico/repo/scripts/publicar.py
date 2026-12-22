#!/usr/bin/env python3
"""
Publica no Instagram os itens da fila cuja hora ja chegou.

Suporta carrossel (item com "arquivos") e imagem unica (item com "arquivo").
A Graph API nao aceita upload direto: ela busca a imagem por URL, por isso os
cards ficam no proprio repositorio e sao servidos por raw.githubusercontent.

Precisa de IG_USER_ID e IG_ACCESS_TOKEN no ambiente.
Com PUBLICAR_DE_VERDADE=0 faz tudo menos chamar a API (ensaio).
"""

import os
import sys
import time
from datetime import datetime

import requests

from comum import RAIZ, agora, gravar_fila, ler_config, ler_fila

API = "https://graph.facebook.com/v21.0"
ESPERA_MAXIMA = 120  # segundos aguardando os containers ficarem prontos
MAX_SLIDES = 10      # teto da propria API para carrossel


def url_publica(config: dict, arquivo: str) -> str:
    prefixo = config.get("caminho_no_repo", "").strip("/")
    caminho = f"{prefixo}/{arquivo}" if prefixo else arquivo
    return (
        f"https://raw.githubusercontent.com/{config['usuario_github']}"
        f"/{config['repositorio_github']}/{config['branch']}/{caminho}"
    )


def criar_container(ig_id: str, token: str, dados: dict) -> str:
    r = requests.post(f"{API}/{ig_id}/media", data={**dados, "access_token": token}, timeout=60)
    r.raise_for_status()
    return r.json()["id"]


def esperar(container: str, token: str) -> None:
    """A Graph API baixa e processa a imagem antes de deixar publicar."""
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
            raise RuntimeError(f"o Instagram recusou o container {container}")
        time.sleep(4)
    raise RuntimeError("os containers nao ficaram prontos a tempo")


def publicar_container(ig_id: str, token: str, container: str) -> str:
    r = requests.post(
        f"{API}/{ig_id}/media_publish",
        data={"creation_id": container, "access_token": token},
        timeout=60,
    )
    r.raise_for_status()
    return r.json()["id"]


def enviar_unico(ig_id: str, token: str, imagem: str, legenda: str) -> str:
    container = criar_container(ig_id, token, {"image_url": imagem, "caption": legenda})
    esperar(container, token)
    return publicar_container(ig_id, token, container)


def enviar_carrossel(ig_id: str, token: str, imagens: list[str], legenda: str) -> str:
    """Um container por slide, depois um container do carrossel com todos."""
    filhos = []
    for imagem in imagens:
        filhos.append(
            criar_container(ig_id, token, {"image_url": imagem, "is_carousel_item": "true"})
        )
    for filho in filhos:
        esperar(filho, token)

    pai = criar_container(
        ig_id,
        token,
        {"media_type": "CAROUSEL", "children": ",".join(filhos), "caption": legenda},
    )
    esperar(pai, token)
    return publicar_container(ig_id, token, pai)


def teste_reel(config: dict, fila: list, ig_id: str, token: str) -> None:
    """Ensaio do Reel: cria o container de video e espera o Instagram aceitar
    ou recusar. NUNCA publica. So roda numa execucao manual com o arquivo
    teste_reel.flag na raiz."""
    item = next((i for i in fila if i.get("reel") and not i.get("publicado")), None)
    if not item:
        print("Teste de Reel: nenhum item pendente com video.")
        return
    url = url_publica(config, item["reel"])
    print(f"Teste de Reel: {url}")
    cab = requests.head(url, allow_redirects=True, timeout=30)
    print(f"  link: HTTP {cab.status_code}, {cab.headers.get('content-type')}, "
          f"{cab.headers.get('content-length')} bytes")
    r = requests.post(f"{API}/{ig_id}/media", data={
        "media_type": "REELS", "video_url": url,
        "caption": "teste tecnico (nao publicar)", "share_to_feed": "true",
        "access_token": token}, timeout=60)
    print(f"  criar container: HTTP {r.status_code} {r.text[:300]}")
    if not r.ok:
        return
    container = r.json()["id"]
    limite = time.time() + 300
    while time.time() < limite:
        s = requests.get(f"{API}/{container}", params={
            "fields": "status_code,status", "access_token": token}, timeout=30).json()
        print(f"  estado: {s.get('status_code')} {s.get('status', '')}")
        if s.get("status_code") in ("FINISHED", "ERROR", "EXPIRED"):
            break
        time.sleep(10)
    print("Teste de Reel encerrado. Nada foi publicado.")


def enviar_reel(config: dict, ig_id: str, token: str, item: dict, legenda: str) -> str:
    """Publica o Reel do item (video em cards/reels). Chamado so depois do
    carrossel ja estar no ar e gravado na fila; qualquer falha aqui e isolada."""
    url = url_publica(config, item["reel"])
    cab = requests.head(url, allow_redirects=True, timeout=30)
    if cab.status_code != 200:
        raise RuntimeError(f"video inacessivel (HTTP {cab.status_code}): {url}")
    container = criar_container(ig_id, token, {
        "media_type": "REELS", "video_url": url,
        "caption": legenda, "share_to_feed": "true",
        # o primeiro quadro dos videos e so ceu escuro; aos 2,5 s o titulo ja
        # esta na tela, e e esse quadro que vira a capa na grade do perfil
        "thumb_offset": str(item.get("capa_ms", 2500))})
    limite = time.time() + 420
    while time.time() < limite:
        s = requests.get(f"{API}/{container}", params={
            "fields": "status_code,status", "access_token": token}, timeout=30).json()
        estado = s.get("status_code")
        print(f"  reel: {estado}")
        if estado == "FINISHED":
            return publicar_container(ig_id, token, container)
        if estado in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"o Instagram recusou o Reel: {s.get('status', '')}")
        time.sleep(10)
    raise RuntimeError("o Reel nao ficou pronto a tempo")


def publicar_reel_avulso(config: dict, fila: list, item: dict, ig_id: str, token: str,
                         de_verdade: bool, momento) -> None:
    """Reel que vai sozinho nos dias sem carrossel (item com tipo reel_avulso).
    Tenta ate 3 vezes (o agendador roda de 15 em 15 min); depois desiste e
    segue a fila, para um video ruim nao travar tudo."""
    print(f"publicando reel avulso — {item.get('tema')} ({item['reel']})")
    if not de_verdade:
        print("  ensaio: nada foi enviado ao Instagram")
        return
    try:
        if not (RAIZ / item["reel"]).exists():
            raise RuntimeError(f"arquivo ausente no repositorio: {item['reel']}")
        post = enviar_reel(config, ig_id, token, item, item.get("legenda") or "")
    except Exception as erro:  # noqa: BLE001
        item["tentativas"] = item.get("tentativas", 0) + 1
        item["erro"] = str(erro)[:300]
        if item["tentativas"] >= 3:
            item["publicado"] = True
            item["resultado"] = "falhou (3 tentativas)"
        gravar_fila(fila)
        sys.exit(f"Falhou: {erro}")
    item["publicado"] = True
    item["resultado"] = post
    item["publicado_em"] = momento.isoformat()
    item.pop("erro", None)
    gravar_fila(fila)
    print(f"  publicado: {post}")


def main() -> None:
    config = ler_config()
    fila = ler_fila()
    de_verdade = os.environ.get("PUBLICAR_DE_VERDADE", "1") != "0"

    ig_id = os.environ.get("IG_USER_ID")
    token = os.environ.get("IG_ACCESS_TOKEN")
    if de_verdade and not (ig_id and token):
        sys.exit("Faltam IG_USER_ID e IG_ACCESS_TOKEN no ambiente.")

    if (os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
            and (RAIZ / "teste_reel.flag").exists()):
        try:
            teste_reel(config, fila, ig_id, token)
        except Exception as erro:  # noqa: BLE001
            print(f"Teste de Reel falhou: {erro}")
        return

    momento = agora(config)
    na_hora = [
        i for i in fila
        if not i.get("publicado") and datetime.fromisoformat(i["quando"]) <= momento
    ]
    if not na_hora:
        print("Nada para publicar agora.")
        return

    # Se varios venceram (o agendador ficou fora do ar), publica so o mais
    # recente e marca o resto: enfileirar posts de uma vez queima alcance.
    # Previsao vencida nao vai ao ar: melhor um silencio que um post errado.
    vencidos = [
        i for i in na_hora
        if i.get("valido_ate") and datetime.fromisoformat(i["valido_ate"]) < momento
    ]
    for v in vencidos:
        print(f"descartado por validade: {v.get('tema')} de {v['quando'][:10]}")
        v["publicado"] = True
        v["resultado"] = "descartado (fora da semana)"
    na_hora = [i for i in na_hora if i not in vencidos]
    if not na_hora:
        gravar_fila(fila)
        print("Tudo o que venceu ja estava fora de prazo. Nada publicado.")
        return

    na_hora.sort(key=lambda i: i["quando"])
    for velho in na_hora[:-1]:
        print(f"pulado por atraso: {velho.get('tema')}")
        velho["publicado"] = True
        velho["resultado"] = "pulado (atraso)"
    item = na_hora[-1]

    if item.get("tipo") == "reel_avulso":
        publicar_reel_avulso(config, fila, item, ig_id, token, de_verdade, momento)
        return

    arquivos = item.get("arquivos") or [item["arquivo"]]
    if len(arquivos) > MAX_SLIDES:
        sys.exit(f"{len(arquivos)} slides; o limite da API e {MAX_SLIDES}.")
    faltando = [a for a in arquivos if not (RAIZ / a).exists()]
    if faltando:
        sys.exit(f"Faltam cards: {', '.join(faltando)}. Rode gerar_cards.py antes.")

    imagens = [url_publica(config, a) for a in arquivos]
    legenda = item.get("legenda") or ""
    forma = "carrossel" if len(imagens) > 1 else "card"
    print(f"publicando {forma} — {item.get('tema')} ({len(imagens)} imagem(ns))")
    for u in imagens:
        print(f"  {u}")

    if not de_verdade:
        print("  ensaio: nada foi enviado ao Instagram")
        return

    try:
        if len(imagens) > 1:
            post = enviar_carrossel(ig_id, token, imagens, legenda)
        else:
            post = enviar_unico(ig_id, token, imagens[0], legenda)
    except Exception as erro:  # noqa: BLE001 - qualquer falha precisa ficar registrada
        item["erro"] = str(erro)[:300]
        gravar_fila(fila)
        sys.exit(f"Falhou: {erro}")

    item["publicado"] = True
    item["resultado"] = post
    item["publicado_em"] = momento.isoformat()
    item.pop("erro", None)
    gravar_fila(fila)
    print(f"  publicado: {post}")

    # Reel do mesmo item, depois do carrossel. Falha aqui nunca desfaz nem
    # repete o carrossel: o item ja esta marcado como publicado.
    if item.get("reel") and not item.get("reel_resultado"):
        if not (RAIZ / item["reel"]).exists():
            print("  reel: arquivo ausente, pulado.")
            return
        try:
            item["reel_resultado"] = enviar_reel(config, ig_id, token, item, legenda)
            item.pop("erro_reel", None)
            print(f"  reel publicado: {item['reel_resultado']}")
        except Exception as erro:  # noqa: BLE001
            item["erro_reel"] = str(erro)[:300]
            print(f"  reel falhou (carrossel segue publicado): {erro}")
        gravar_fila(fila)


if __name__ == "__main__":
    main()
