"""Traduz o schema da fonte para o contrato do site."""
from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field, ValidationError, field_validator

from .brazil import BrazilMask


class Hotspot(BaseModel):
    id: int
    frp: float
    state: str
    satellite: str
    confidence: str
    acquiredAt: datetime
    lon: float = Field(ge=-180, le=180)
    lat: float = Field(ge=-90, le=90)

    @field_validator("acquiredAt")
    @classmethod
    def _as_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


FRP_BANDS = (0, 5, 15, 50, 150)


def frp_band(frp: float) -> int:
    """Índice 0..4 da faixa de FRP, igual ao usado na legenda do site."""
    band = 0
    for index, minimum in enumerate(FRP_BANDS):
        if frp >= minimum:
            band = index
    return band


def normalize(raw: list[dict], mask: BrazilMask) -> tuple[list[Hotspot], int]:
    """Valida, filtra o Brasil e normaliza. Devolve (pontos, total_recebido)."""
    spots, total, _ = normalize_counted(raw, mask)
    return spots, total


def normalize_counted(raw: list[dict], mask: BrazilMask) -> tuple[list[Hotspot], int, int]:
    """Como ``normalize``, mas devolve também quantos registros falharam na validação."""
    spots: list[Hotspot] = []
    skipped = 0

    for record in raw:
        try:
            geometry = record["geom"]
            lon, lat = geometry["coordinates"][0], geometry["coordinates"][1]
            candidate = Hotspot(
                id=record["id"],
                frp=round(max(0.0, float(record["frp"])), 2),
                state="",
                satellite=record.get("satelite") or record.get("satellite") or "",
                confidence=record.get("confidence") or "",
                acquiredAt=record["dt_aquisicao"],
                lon=lon,
                lat=lat,
            )
        except (KeyError, TypeError, ValueError, IndexError, ValidationError):
            skipped += 1
            continue

        state = mask.locate(candidate.lon, candidate.lat)
        if state is None:
            continue

        spots.append(candidate.model_copy(update={"state": state}))

    spots.sort(key=lambda spot: spot.acquiredAt)
    return spots, len(raw), skipped
