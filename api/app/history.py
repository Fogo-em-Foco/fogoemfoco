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
    # Pontos do Brasil que a fonte entregou em ?data=D mas caem em outro dia de São Paulo.
    # Não entram nos totais; ficam só no relatório do job para auditoria.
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


def aggregate(raw: list[dict], mask: BrazilMask, day: date, *, today: date, fetched_at: datetime) -> DaySummary:
    """Recalcula o dia do zero a partir da resposta bruta. Nunca soma em cima do gravado."""
    spots, total_source, invalid = normalize_counted(raw, mask)
    if total_source and invalid / total_source > HISTORY_MAX_INVALID_SHARE:
        # Schema da fonte mudou? Melhor falhar (linha gravada fica intacta) que gravar zero.
        raise SipamError(f"formato inesperado: {invalid} de {total_source} registros inválidos")

    by_state: Counter[str] = Counter()
    by_band: Counter[int] = Counter()
    outside = 0
    for spot in spots:
        if spot.acquiredAt.astimezone(SAO_PAULO).date() != day:
            outside += 1
            continue
        by_state[spot.state] += 1
        by_band[frp_band(spot.frp)] += 1

    total = sum(by_state.values())
    return DaySummary(
        date=day,
        total_detections=total,
        total_source=total_source,
        by_state=dict(sorted(by_state.items())),
        by_frp_band={str(band): by_band.get(band, 0) for band in range(FRP_BAND_COUNT)},
        is_complete=day < today,
        fetched_at=fetched_at,
        outside_day=outside,
    )


async def collect_day(
    day: date,
    mask: BrazilMask,
    *,
    today: date,
    timeout: float = CRON_DAY_TIMEOUT_SECONDS,
) -> DaySummary | None:
    """Busca e agrega um dia.

    Devolve ``None`` quando a fonte respondeu 404. Decisão do autor (2026-12-20):
    404 nunca vira zero, porque na prática quer dizer alimentação parada, dado ainda
    não ingerido ou dia fora da janela; um dia com zero detecções reais é
    improvável, já que a fonte cobre mais que o Brasil. Erros de rede ou 5xx sobem
    como ``SipamError``. Nos dois casos quem chama não grava nada.
    """
    fetched_at = datetime.now(timezone.utc)
    try:
        raw = await fetch_detections(date=day.isoformat(), strict_404=True, timeout=timeout)
    except SipamNotFound:
        return None
    return aggregate(raw, mask, day, today=today, fetched_at=fetched_at)


async def run_daily(store: SummaryStore, mask: BrazilMask, *, today: date | None = None) -> list[DayResult]:
    """Job diário: recalcula D-1..D-N em paralelo e faz upsert de cada dia que deu certo.

    404, falha ou prazo esgotado não tocam na linha existente; a próxima execução
    tenta de novo (até D-3).
    """
    today = today or today_in_sao_paulo()
    days = [today - timedelta(days=offset) for offset in range(1, CRON_LOOKBACK_DAYS + 1)]

    async def one(day: date) -> DayResult:
        try:
            # O timeout do httpx vale por fase (conexão, cada leitura); este é o prazo total do dia.
            summary = await asyncio.wait_for(
                collect_day(day, mask, today=today),
                timeout=CRON_DAY_TIMEOUT_SECONDS,
            )
        except SipamError as exc:
            return DayResult(date=day, status="failed", detail=str(exc))
        except TimeoutError:
            return DayResult(date=day, status="failed", detail="prazo do dia esgotado")
        if summary is None:
            return DayResult(date=day, status="not_found", detail="a fonte respondeu 404; nada gravado")
        try:
            await store.upsert(summary)
        except Exception as exc:  # noqa: BLE001 - erro do banco vira relatório, sem derrubar os outros dias
            return DayResult(date=day, status="failed", detail=f"banco: {exc.__class__.__name__}")
        return DayResult(
            date=day,
            status="saved",
            total_detections=summary.total_detections,
            is_complete=summary.is_complete,
            outside_day=summary.outside_day,
        )

    return list(await asyncio.gather(*(one(day) for day in days)))
