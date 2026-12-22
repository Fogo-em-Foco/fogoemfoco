"""Histórico antigo do Brasil (SIPAM), congelado e só para leitura até a Fase 3 (DEC-023)."""
from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from .config import HISTORY_TIME_ZONE

SAO_PAULO = ZoneInfo(HISTORY_TIME_ZONE)


def today_in_sao_paulo(now: datetime | None = None) -> date:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(SAO_PAULO).date()
