"""Faixas de FRP (potência radiativa, MW) da legenda do site (DEC-013)."""
from __future__ import annotations

FRP_BANDS = (0, 5, 15, 50, 150)


def frp_band(frp: float) -> int:
    """Índice 0..4 da faixa de FRP, igual ao usado na legenda do site."""
    band = 0
    for index, minimum in enumerate(FRP_BANDS):
        if frp >= minimum:
            band = index
    return band
