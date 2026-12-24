"""Coleta diária global (V3, Fase 2): um dia UTC da FIRMS vira CSV bruto + totais.

Uma conta só para o job e para o backfill. Cada dia é recalculado do zero e gravado
inteiro numa transação; nada é somado ao que já estava no banco.
"""
from __future__ import annotations

import asyncio
import gzip
import logging
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Literal, Protocol

from .config import (
    CRON_BUDGET_SECONDS,
    CRON_LOOKBACK_DAYS,
    CRON_MAX_RECOVERED_DAYS,
    CRON_REBUILD_BUDGET_SECONDS,
    KEEP_STORED_BELOW,
    RAW_RETENTION_DAYS,
)
from .countries import locate
from .firms import FirmsError, SourceCsv, fetch_sources
from .frp import FRP_BANDS, frp_band
from .geojson import ready_body

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GlobalDay:
    day: date  # dia UTC
    total: int
    by_satellite: dict[str, int]
    by_day_night: dict[str, int]
    by_frp_band: dict[str, int]
    by_country: dict[str, int]
    no_country: int
    max_frp: float
    invalid: int
    raw: dict[str, bytes]  # produto da FIRMS -> CSV original em gzip
    fetched_at: datetime
    ready: bytes | None = None  # resposta de /api/focos já montada; sem ela, o servidor monta na hora


@dataclass(frozen=True)
class DayResult:
    day: date
    status: Literal["saved", "kept", "empty", "failed", "postponed"]
    total: int | None = None
    detail: str | None = None


class DailyStore(Protocol):
    @property
    def alive(self) -> bool: ...
    async def settled_days(self, start: date, end: date) -> set[date]: ...
    async def save_day(self, summary: GlobalDay) -> bool: ...
    async def purge_raw(self, before: date) -> int: ...
    async def days_without_ready(self) -> list[date]: ...
    async def raw_with_time(self, day: date) -> tuple[dict[str, bytes], datetime] | None: ...
    async def save_ready(self, day: date, body: bytes, fetched_at: datetime) -> None: ...


def today_utc() -> date:
    return datetime.now(timezone.utc).date()


def looks_incomplete(new: dict[str, int], stored: dict[str, int]) -> bool:
    """Algum satélite caiu muito em relação ao guardado?"""
    return any(new.get(satellite, 0) < count * KEEP_STORED_BELOW for satellite, count in stored.items())


def summarize(day: date, sources: list[SourceCsv], *, fetched_at: datetime) -> GlobalDay | None:
    """``None`` se algum satélite veio sem nenhuma detecção no mundo todo.

    Isso é dado que ainda não chegou ou falha do satélite, nunca um zero real: gravar
    faria um dia pela metade parecer uma queda.
    """
    if any(not source.detections for source in sources):
        return None
    detections = [detection for source in sources for detection in source.detections]
    if any(detection.acquired_at.date() != day for detection in detections):
        raise FirmsError("a FIRMS devolveu detecções de outro dia")

    countries = Counter(locate([(d.longitude, d.latitude) for d in detections]))
    no_country = countries.pop(None, 0)
    bands = Counter(frp_band(d.frp) for d in detections)
    # mtime=0: o mesmo CSV gera sempre os mesmos bytes.
    raw = {source.source: gzip.compress(source.text.encode(), 9, mtime=0) for source in sources}
    return GlobalDay(
        day=day,
        total=len(detections),
        by_satellite=dict(sorted(Counter(d.satellite for d in detections).items())),
        by_day_night=dict(sorted(Counter(d.daynight for d in detections).items())),
        by_frp_band={str(band): bands.get(band, 0) for band in range(len(FRP_BANDS))},
        by_country=dict(sorted(countries.items())),
        no_country=no_country,
        max_frp=max(d.frp for d in detections),
        invalid=sum(source.invalid for source in sources),
        raw=raw,
        fetched_at=fetched_at,
        ready=_ready_or_none(day, raw, fetched_at),
    )


def _ready_or_none(day: date, raw: dict[str, bytes], fetched_at: datetime) -> bytes | None:
    """A resposta pronta é só um atalho: não conseguir montá-la não impede guardar o dia."""
    try:
        return ready_body(raw, fetched_at)
    except Exception as exc:  # noqa: BLE001
        logger.warning("resposta pronta de %s não montada: %s", day, exc.__class__.__name__)
        return None


async def collect_day(day: date) -> GlobalDay | None:
    sources = await fetch_sources(day=day)
    return await asyncio.to_thread(summarize, day, sources, fetched_at=datetime.now(timezone.utc))


def days_to_collect(today: date, settled: set[date]) -> list[date]:
    """D-1..D-3 sempre (chegam dados atrasados) e alguns dos dias mais antigos que faltam.

    O ponto de partida gira a cada dia: dias que nunca dão certo (satélite fora do ar,
    por exemplo) não podem travar a recuperação dos outros.
    """
    recent = [today - timedelta(days=offset) for offset in range(1, CRON_LOOKBACK_DAYS + 1)]
    older = [today - timedelta(days=offset) for offset in range(CRON_LOOKBACK_DAYS + 1, RAW_RETENTION_DAYS + 1)]
    missing = [day for day in older if day not in settled]
    if len(missing) > CRON_MAX_RECOVERED_DAYS:
        start = today.toordinal() * CRON_MAX_RECOVERED_DAYS % len(missing)
        missing = (missing[start:] + missing[:start])[:CRON_MAX_RECOVERED_DAYS]
    return recent + missing


async def _collect_and_save(store: DailyStore, day: date) -> DayResult:
    try:
        summary = await collect_day(day)
    except FirmsError as exc:
        return DayResult(day, "failed", detail=str(exc))
    if summary is None:
        return DayResult(day, "empty", detail="um satélite sem detecções; nada gravado")
    try:
        saved = await store.save_day(summary)
    except Exception as exc:  # noqa: BLE001 - erro do banco vira relatório, sem derrubar os outros dias
        return DayResult(day, "failed", detail=f"banco: {exc.__class__.__name__}")
    if not saved:
        return DayResult(day, "kept", total=summary.total, detail="bem menor que o guardado; mantido o anterior")
    return DayResult(day, "saved", total=summary.total)


async def run_daily(store: DailyStore, *, today: date | None = None) -> list[DayResult]:
    """Um dia que falha não toca no que está gravado; uma próxima execução tenta de novo."""
    today = today or today_utc()
    started = time.monotonic()
    # Primeiro o banco: sem ele (ou sem as tabelas), nem consulta a FIRMS.
    settled = await store.settled_days(today - timedelta(days=RAW_RETENTION_DAYS), today - timedelta(days=1))
    report: list[DayResult] = []
    for day in days_to_collect(today, settled):
        if not store.alive:
            result = DayResult(day, "postponed", detail="conexão com o banco perdida")
        elif time.monotonic() - started > CRON_BUDGET_SECONDS:
            result = DayResult(day, "postponed", detail="sem tempo nesta execução")
        else:
            result = await _collect_and_save(store, day)
        if result.status != "saved":
            logger.warning("coleta de %s: %s (%s)", day, result.status, result.detail)
        report.append(result)

    if store.alive and any(result.status == "saved" for result in report):
        try:
            await store.purge_raw(today - timedelta(days=RAW_RETENTION_DAYS))
        except Exception as exc:  # noqa: BLE001 - os dias já estão gravados; a limpeza fica para amanhã
            logger.warning("limpeza dos brutos: %s", exc.__class__.__name__)
    return report


async def rebuild_ready(store: DailyStore, *, started: float) -> int:
    """Refaz, sem consultar a FIRMS, as respostas que faltam ou são de outra versão.

    Nada aqui derruba a coleta: o dia sem resposta pronta só fica mais lento de abrir.
    """
    rebuilt = 0
    if time.monotonic() - started > CRON_REBUILD_BUDGET_SECONDS:
        return rebuilt  # nem a consulta: ela também gasta dos 300 s
    try:
        for day in await store.days_without_ready():
            if time.monotonic() - started > CRON_REBUILD_BUDGET_SECONDS:
                break
            stored = await store.raw_with_time(day)
            body = await asyncio.to_thread(_ready_or_none, day, *stored) if stored else None
            if body is not None and stored is not None:
                await store.save_ready(day, body, stored[1])
                rebuilt += 1
    except Exception as exc:  # noqa: BLE001
        logger.warning("respostas prontas: %s", exc.__class__.__name__)
    return rebuilt
