"""Coisas que todos os scripts usam: caminhos, config, fila."""

import json
import re
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
CONFIG = RAIZ / "config.json"
FILA = RAIZ / "fila.json"
CARDS = RAIZ / "cards"
EDITORIAL = RAIZ / "editorial.md"

DIAS = {"seg": 0, "ter": 1, "qua": 2, "qui": 3, "sex": 4, "sab": 5, "dom": 6}


def ler_config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def ler_fila() -> list[dict]:
    if not FILA.exists():
        return []
    return json.loads(FILA.read_text(encoding="utf-8"))


def gravar_fila(fila: list[dict]) -> None:
    FILA.write_text(
        json.dumps(fila, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def slug(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sem_acento.lower()).strip("-")


def agora(config: dict) -> datetime:
    return datetime.now(ZoneInfo(config["fuso"]))


def proximas_vagas(config: dict, quantas: int, depois_de: datetime) -> list[tuple]:
    """As proximas N vagas da grade: (datetime, tipo do post)."""
    por_dia = {DIAS[g["dia"]]: g["tipo"] for g in config["grade"]}
    hora, minuto = (int(x) for x in config["hora_local"].split(":"))
    fuso = ZoneInfo(config["fuso"])

    vagas = []
    dia = depois_de.astimezone(fuso).replace(
        hour=hora, minute=minuto, second=0, microsecond=0
    )
    if dia <= depois_de:
        dia += timedelta(days=1)

    while len(vagas) < quantas:
        if dia.weekday() in por_dia:
            vagas.append((dia, por_dia[dia.weekday()]))
        dia += timedelta(days=1)
    return vagas


def ultimo_horario(fila: list[dict], config: dict) -> datetime:
    """A data do ultimo item agendado, ou agora se a fila estiver vazia."""
    fuso = ZoneInfo(config["fuso"])
    marcados = [datetime.fromisoformat(i["quando"]) for i in fila
                if i.get("quando") and i.get("tipo") != "reel_avulso"]
    if not marcados:
        return agora(config)
    return max(marcados).astimezone(fuso)


def pendentes(fila: list[dict]) -> list[dict]:
    return [i for i in fila if not i.get("publicado") and i.get("tipo") != "reel_avulso"]
