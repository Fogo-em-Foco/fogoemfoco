"""Cliente da API da NASA FIRMS. Fonte única de detecções da V3 (DEC-022).

A chave vai no caminho da URL. Por isso nenhuma mensagem de erro repete a URL, as
exceções do httpx não são encadeadas e o log de requisições do httpx fica desligado.
"""
from __future__ import annotations

import asyncio
import csv
import gzip
import io
import logging
import os
from datetime import date, datetime, timezone
from functools import lru_cache
from typing import Literal, NamedTuple

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .config import (
    FIRMS_BASE_URL,
    FIRMS_DEADLINE_SECONDS,
    FIRMS_INVALID_TOLERANCE,
    FIRMS_MAX_DAY_RANGE,
    FIRMS_MAX_INVALID_SHARE,
    FIRMS_SOURCES,
    FIRMS_TIMEOUT_SECONDS,
    USER_AGENT,
)

# Em nível INFO o httpx registra a URL completa, com a chave dentro.
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

COLUMNS = frozenset(
    {
        "latitude", "longitude", "bright_ti4", "scan", "track", "acq_date", "acq_time",
        "satellite", "instrument", "confidence", "version", "bright_ti5", "frp", "daynight",
    }
)  # fmt: skip


class FirmsError(RuntimeError):
    """Falha ao falar com a FIRMS. A mensagem nunca contém a chave nem a URL."""


class FirmsKeyMissing(FirmsError):
    """Sem ``FIRMS_MAP_KEY``. O app sobe; só as rotas de detecção respondem 503."""


class Detection(BaseModel):
    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    frp: float = Field(ge=0)
    satellite: Literal["N20", "N21"]
    confidence: Literal["l", "n", "h"]
    daynight: Literal["D", "N"]
    acquired_at: datetime


class SourceCsv(NamedTuple):
    """Um satélite: o CSV original e o que dele passou na validação."""

    source: str
    text: str
    detections: list[Detection]
    invalid: int


def map_key() -> str:
    key = os.environ.get("FIRMS_MAP_KEY", "").strip()
    if not key:
        raise FirmsKeyMissing("FIRMS_MAP_KEY não configurada")
    return key


# Um dia tem ~100 mil linhas e no máximo 1.440 horários: converte cada um uma vez só.
@lru_cache(maxsize=4096)
def _acquired_at(acq_date: str, acq_time: str) -> datetime:
    """``acq_time`` é HHMM em UTC sem zeros à esquerda: ``13`` é 00:13."""
    return datetime.strptime(f"{acq_date} {acq_time.zfill(4)}", "%Y-%m-%d %H%M").replace(tzinfo=timezone.utc)


def parse_csv(text: str) -> tuple[list[Detection], int]:
    """Valida o CSV. Devolve (detecções, linhas inválidas); mudança de formato é erro."""
    try:
        return _parse(text)
    except csv.Error:
        raise FirmsError("a FIRMS devolveu um formato inesperado") from None


def _parse(text: str) -> tuple[list[Detection], int]:
    # csv.reader e não DictReader: montar um dicionário por linha custava boa parte da leitura.
    reader = csv.reader(io.StringIO(text))
    position = {name: index for index, name in enumerate(next(reader, ()))}
    # A FIRMS também manda avisos em texto puro: sem o cabeçalho certo, não é dado.
    if not COLUMNS.issubset(position):
        raise FirmsError("a FIRMS devolveu um formato inesperado")
    latitude, longitude, frp, satellite, confidence, daynight, acq_date, acq_time = (
        position[name]
        for name in ("latitude", "longitude", "frp", "satellite", "confidence", "daynight", "acq_date", "acq_time")
    )

    detections: list[Detection] = []
    invalid = 0
    for row in reader:
        if not row:
            continue  # linha em branco
        try:
            detections.append(
                Detection(
                    latitude=row[latitude],
                    longitude=row[longitude],
                    frp=row[frp],
                    satellite=row[satellite],
                    confidence=row[confidence],
                    daynight=row[daynight],
                    acquired_at=_acquired_at(row[acq_date], row[acq_time]),
                )
            )
        except (IndexError, ValueError, ValidationError):  # IndexError: linha cortada
            invalid += 1

    total = len(detections) + invalid
    if invalid:
        logger.warning("FIRMS: %d de %d registros inválidos", invalid, total)
    mostly_invalid = invalid * 2 > total
    if mostly_invalid or (invalid > FIRMS_INVALID_TOLERANCE and invalid / total > FIRMS_MAX_INVALID_SHARE):
        raise FirmsError(f"formato inesperado: {invalid} de {total} registros inválidos")
    return detections, invalid


async def _fetch_source(
    client: httpx.AsyncClient, key: str, source: str, day: date, day_range: int
) -> SourceCsv:
    path = f"/api/area/csv/{key}/{source}/world/{day_range}/{day.isoformat()}"
    try:
        response = await client.get(path)
    except httpx.TimeoutException:
        raise FirmsError("tempo esgotado ao consultar a FIRMS") from None
    except httpx.HTTPError as exc:
        raise FirmsError(f"falha de rede ao consultar a FIRMS: {exc.__class__.__name__}") from None
    if response.status_code != 200:
        raise FirmsError(f"a FIRMS respondeu {response.status_code}")
    # Dezenas de milhares de linhas: fora do event loop.
    detections, invalid = await asyncio.to_thread(parse_csv, response.text)
    return SourceCsv(source, response.text, detections, invalid)


async def fetch_sources(*, day: date, day_range: int = 1) -> list[SourceCsv]:
    """Os dois satélites, ``day_range`` dias UTC a partir de ``day``.

    Se um satélite falhar, falha tudo: metade dos pontos pareceria queda real.
    """
    if not 1 <= day_range <= FIRMS_MAX_DAY_RANGE:
        raise ValueError(f"day_range deve ficar entre 1 e {FIRMS_MAX_DAY_RANGE}")
    key = map_key()
    try:
        async with asyncio.timeout(FIRMS_DEADLINE_SECONDS):
            return await _fetch_all(key, day, day_range)
    except TimeoutError:
        raise FirmsError("tempo esgotado ao consultar a FIRMS") from None


async def fetch_world(*, day: date, day_range: int = 1) -> tuple[list[Detection], int]:
    """Detecções do mundo todo nos dois satélites, em ordem de horário."""
    sources = await fetch_sources(day=day, day_range=day_range)
    detections = [detection for source in sources for detection in source.detections]
    detections.sort(key=lambda detection: detection.acquired_at)
    return detections, sum(source.invalid for source in sources)


def read_stored(raw: dict[str, bytes]) -> tuple[list[Detection], int]:
    """O mesmo que ``fetch_world``, a partir do CSV que o job diário guardou."""
    parsed = [parse_csv(gzip.decompress(raw[source]).decode()) for source in FIRMS_SOURCES]
    detections = [detection for source, _ in parsed for detection in source]
    detections.sort(key=lambda detection: detection.acquired_at)
    return detections, sum(invalid for _, invalid in parsed)


async def _fetch_all(key: str, day: date, day_range: int) -> list[SourceCsv]:
    async with httpx.AsyncClient(
        base_url=FIRMS_BASE_URL,
        timeout=FIRMS_TIMEOUT_SECONDS,
        headers={"User-Agent": USER_AGENT, "Accept": "text/csv"},
        follow_redirects=False,
    ) as client:
        return await asyncio.gather(
            *(_fetch_source(client, key, source, day, day_range) for source in FIRMS_SOURCES)
        )
