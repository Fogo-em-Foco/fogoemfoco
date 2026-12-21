"""Resumo diário de detecções (#9).

Uma conta só, usada pelo job diário e pelo backfill: buscar ``?data=`` na SIPAM,
filtrar o Brasil com a mesma máscara do ``/api/focos``, manter só o dia civil de
São Paulo e contar por estado e por faixa de FRP (DEC-013).
"""
from __future__ import annotations

import asyncio
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Literal, Protocol
from zoneinfo import ZoneInfo

from .brazil import BrazilMask
from .config import (
    CRON_DAY_TIMEOUT_SECONDS,
    CRON_LOOKBACK_DAYS,
    HISTORY_MAX_INVALID_SHARE,
    HISTORY_TIME_ZONE,
)
from .normalize import FRP_BANDS, frp_band, normalize_counted
from .sipam import SipamError, SipamNotFound, fetch_detections

SAO_PAULO = ZoneInfo(HISTORY_TIME_ZONE)
FRP_BAND_COUNT = len(FRP_BANDS)


@dataclass(frozen=True)
class DaySummary:
    date: date
    total_detections: int
    total_source: int
    by_state: dict[str, int]
    by_frp_band: dict[str, int]
    is_complete: bool
    fetched_at: datetime
    # Pontos do Brasil do começo de ?data=D (antes das 03:00Z) que pertencem a D-1 e são
    # contados lá, pela cauda. Só para auditoria no relatório do job.
    outside_day: int = 0


@dataclass
class DayResult:
    date: date
    status: Literal["saved", "not_found", "failed"]
    total_detections: int | None = None
    is_complete: bool | None = None
    detail: str | None = None
    outside_day: int = field(default=0)


class SummaryStore(Protocol):
    async def upsert(self, summary: DaySummary) -> None: ...


def today_in_sao_paulo(now: datetime | None = None) -> date:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(SAO_PAULO).date()


def _sp_day_of_raw(record: dict) -> date | None:
    """Dia de São Paulo de um registro bruto, só para contar ``total_source``."""
    try:
        when = datetime.fromisoformat(str(record["dt_aquisicao"]).replace("Z", "+00:00"))
    except (KeyError, TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(SAO_PAULO).date()


def _validated(raw: list[dict], mask: BrazilMask) -> list:
    spots, total, invalid = normalize_counted(raw, mask)
    if total and invalid / total > HISTORY_MAX_INVALID_SHARE:
        # Schema da fonte mudou? Melhor falhar (linha gravada fica intacta) que gravar zero.
        raise SipamError(f"formato inesperado: {invalid} de {total} registros inválidos")
    return spots


def aggregate(
    raw_day: list[dict],
    raw_next: list[dict],
    mask: BrazilMask,
    day: date,
    *,
    today: date,
    fetched_at: datetime,
) -> DaySummary:
    """Recalcula o dia D de São Paulo do zero. Nunca soma em cima do gravado.

    ``?data=`` da SIPAM é o dia UTC (medido em 2026-12-21: ``?data=2026-12-06``
    começa às 02:58Z, que é 23:58 de 05/12 em São Paulo). O dia D de São Paulo vai
    de D 03:00Z a D+1 03:00Z, então junta ``?data=D`` (sem o começo, que é de D-1)
    com a cauda de ``?data=D+1`` (antes das 03:00Z).
    """
    day_spots = _validated(raw_day, mask)
    next_spots = _validated(raw_next, mask)

    def in_day(spot) -> bool:
        return spot.acquiredAt.astimezone(SAO_PAULO).date() == day

    # Começo de ?data=D (antes das 03:00Z): pertence a D-1 e é contado lá, pela cauda.
    moved = sum(1 for spot in day_spots if not in_day(spot))
    kept = [spot for spot in day_spots if in_day(spot)] + [spot for spot in next_spots if in_day(spot)]

    by_state: Counter[str] = Counter(spot.state for spot in kept)
    by_band: Counter[int] = Counter(frp_band(spot.frp) for spot in kept)

    # Brutos recebidos que pertencem a D (registros sem horário legível de ?data=D ficam em D).
    total_source = sum(1 for r in raw_day if _sp_day_of_raw(r) in (day, None)) + sum(
        1 for r in raw_next if _sp_day_of_raw(r) == day
    )
    total = sum(by_state.values())
    return DaySummary(
        date=day,
        total_detections=total,
        total_source=total_source,
        by_state=dict(sorted(by_state.items())),
        by_frp_band={str(band): by_band.get(band, 0) for band in range(FRP_BAND_COUNT)},
        is_complete=day < today,
        fetched_at=fetched_at,
        outside_day=moved,
    )


async def fetch_utc_day(day: date, *, timeout: float = CRON_DAY_TIMEOUT_SECONDS) -> list[dict] | None:
    """Busca ``?data=`` (um dia UTC). ``None`` quando a fonte respondeu 404.

    Erros de rede, 5xx e formato inesperado sobem como ``SipamError``.
    """
    try:
        return await fetch_detections(date=day.isoformat(), strict_404=True, timeout=timeout)
    except SipamNotFound:
        return None


def build_day(
    day: date,
    raw_day: list[dict] | None,
    raw_next: list[dict] | None,
    mask: BrazilMask,
    *,
    today: date,
    fetched_at: datetime,
) -> DaySummary | None:
    """Monta o dia D a partir de ``?data=D`` e ``?data=D+1`` já buscados com sucesso.

    - 404 em ``?data=D`` (``raw_day is None``): devolve ``None`` e nada é gravado.
      Decisão do autor (2026-12-20): 404 nunca vira zero.
    - 404 em ``?data=D+1`` (``raw_next is None``): NÃO é falha. Quer dizer que não há
      pontos na cauda (D+1 antes das 03:00Z); o dia D é montado só com ``?data=D``.
      Decisão do autor (2026-12-21).
    - Erro de rede ou 5xx em qualquer um dos dois não chega aqui: quem chama não grava
      o dia, para não gravar subcontagem.
    """
    if raw_day is None:
        return None
    return aggregate(raw_day, raw_next or [], mask, day, today=today, fetched_at=fetched_at)


async def run_daily(store: SummaryStore, mask: BrazilMask, *, today: date | None = None) -> list[DayResult]:
    """Job diário: recalcula D-1..D-N e faz upsert de cada dia que deu certo.

    Busca em paralelo os dias UTC D-N..D-1+1 (uma vez cada, com prazo total por
    busca) e monta cada dia de São Paulo com a cauda do dia seguinte. 404 em D,
    falha em D ou D+1 e prazo esgotado não tocam na linha existente; a próxima
    execução tenta de novo (até D-3).
    """
    today = today or today_in_sao_paulo()
    days = [today - timedelta(days=offset) for offset in range(1, CRON_LOOKBACK_DAYS + 1)]
    utc_days = sorted({d for day in days for d in (day, day + timedelta(days=1))})
    fetched_at = datetime.now(timezone.utc)

    async def fetch(utc_day: date) -> list[dict] | None:
        try:
            # O timeout do httpx vale por fase (conexão, cada leitura); este é o prazo total da busca.
            return await asyncio.wait_for(fetch_utc_day(utc_day), timeout=CRON_DAY_TIMEOUT_SECONDS)
        except TimeoutError as exc:
            raise SipamError("prazo da busca esgotado") from exc

    results = await asyncio.gather(*(fetch(d) for d in utc_days), return_exceptions=True)
    fetched: dict[date, object] = dict(zip(utc_days, results))

    def failure(value: object) -> str | None:
        if isinstance(value, SipamError):
            return str(value)
        if isinstance(value, BaseException):
            return f"erro inesperado: {value.__class__.__name__}"
        return None

    report: list[DayResult] = []
    for day in days:
        raw_day, raw_next = fetched[day], fetched[day + timedelta(days=1)]
        if (reason := failure(raw_day)) is not None:
            report.append(DayResult(date=day, status="failed", detail=reason))
            continue
        if raw_day is not None and (reason := failure(raw_next)) is not None:
            # Sem a cauda, o dia ficaria subcontado: não grava.
            report.append(DayResult(date=day, status="failed", detail=f"cauda D+1: {reason}"))
            continue
        try:
            summary = build_day(day, raw_day, raw_next, mask, today=today, fetched_at=fetched_at)  # type: ignore[arg-type]
        except SipamError as exc:
            report.append(DayResult(date=day, status="failed", detail=str(exc)))
            continue
        if summary is None:
            report.append(DayResult(date=day, status="not_found", detail="a fonte respondeu 404; nada gravado"))
            continue
        try:
            await store.upsert(summary)
        except Exception as exc:  # noqa: BLE001 - erro do banco vira relatório, sem derrubar os outros dias
            report.append(DayResult(date=day, status="failed", detail=f"banco: {exc.__class__.__name__}"))
            continue
        report.append(
            DayResult(
                date=day,
                status="saved",
                total_detections=summary.total_detections,
                is_complete=summary.is_complete,
                outside_day=summary.outside_day,
            )
        )
    return report
