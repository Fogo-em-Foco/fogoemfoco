"""Faixas de FRP (potência radiativa, MW) da legenda do site (DEC-013)."""
from __future__ import annotations

from bisect import bisect_right

FRP_BANDS = (0, 5, 15, 50, 150)


def frp_band(frp: float) -> int:
    """Índice 0..4 da faixa de FRP, igual ao usado na legenda do site."""
    return bisect_right(FRP_BANDS, frp, lo=1) - 1
