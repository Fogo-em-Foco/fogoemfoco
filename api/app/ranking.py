"""Números por país das detecções de uma resposta: o ranking e os extremos do mapa."""
from __future__ import annotations

import math
from collections import Counter

from .countries import locate, names
from .firms import Detection

RANKING_SIZE = 5


def _most_common(codes: Counter) -> list[tuple[str, int]]:
    # Empate: ordem do código, para a mesma lista sair sempre igual.
    return sorted(codes.items(), key=lambda item: (-item[1], item[0]))


def _only(codes: set[str | None]) -> str | None:
    return next(iter(codes)) if len(codes) == 1 else None


def summarize(detections: list[Detection]) -> dict | None:
    """``None`` sem detecções.

    ``country`` é ``None`` fora do mapa simplificado (mar ou ilha pequena) e nos empates
    entre países: a tela não aponta um vencedor que não existe.
    """
    if not detections:
        return None
    codes = locate([(d.longitude, d.latitude) for d in detections])
    totals = Counter(code for code in codes if code)
    name = names()

    def country(code: str | None) -> dict[str, str] | None:
        return name[code] if code else None

    everyone = range(len(detections))
    highest = max(d.frp for d in detections)
    strongest = {code for code, d in zip(codes, detections) if d.frp == highest}
    north = max(everyone, key=lambda i: detections[i].latitude)
    south = min(everyone, key=lambda i: detections[i].latitude)
    # Quadrados de 1 grau. O país é o que tem mais detecções dentro dele.
    squares = [(math.floor(d.longitude), math.floor(d.latitude)) for d in detections]
    square, in_square = min(Counter(squares).items(), key=lambda item: (-item[1], item[0]))
    square_codes = Counter(code for code, where in zip(codes, squares) if where == square and code)

    return {
        "count": len(totals),
        "outside": codes.count(None),
        "ranking": [{**name[code], "total": total} for code, total in _most_common(totals)[:RANKING_SIZE]],
        "strongest": country(_only(strongest)),
        "north": {"latitude": detections[north].latitude, "country": country(codes[north])},
        "south": {"latitude": detections[south].latitude, "country": country(codes[south])},
        "square": {
            "total": in_square,
            "country": country(_only({code for code, n in square_codes.items() if n == max(square_codes.values())})),
        },
    }
