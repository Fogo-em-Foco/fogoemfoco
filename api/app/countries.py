"""País de cada detecção, pelas fronteiras do Natural Earth 1:50m (domínio público).

São fronteiras "de facto" simplificadas, só para contagem: perto de uma divisa o país
pode sair trocado (0,4% dos pontos diferem da malha 1:10m, medido em 2026-12-22).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

BORDERS_PATH = Path(__file__).resolve().parent.parent / "data" / "countries.geojson"

# A costa simplificada deixa pontos de terra no mar: até ~5 km valem para o país mais
# próximo. Mais longe (plataformas de petróleo, por exemplo), fica sem país.
COAST_SLACK_DEGREES = 0.05


def _features() -> list[dict]:
    return json.loads(BORDERS_PATH.read_text(encoding="utf-8"))["features"]


@lru_cache(maxsize=1)
def names() -> dict[str, dict[str, str]]:
    """Nome de cada código nos dois idiomas do site."""
    return {p["code"]: {"en": p["en"], "pt": p["pt"]} for p in (f["properties"] for f in _features())}


@lru_cache(maxsize=1)
def _borders():
    # Importado aqui: só quem conta por país paga por isso, e não a partida do app.
    import shapely
    from shapely.geometry import shape

    features = _features()
    # Cada ilha ou pedaço separado: o índice descarta muito mais com caixas pequenas.
    parts, owners = shapely.get_parts([shape(f["geometry"]) for f in features], return_index=True)
    shapely.prepare(parts)
    return shapely.STRtree(parts), [features[owner]["properties"]["code"] for owner in owners]


def locate(points: list[tuple[float, float]]) -> list[str | None]:
    """Código ADM0_A3 de cada ponto (lon, lat), ou ``None`` longe de qualquer país."""
    if not points:
        return []
    import shapely

    tree, codes = _borders()
    geometries = shapely.points(points)
    found: list[str | None] = [None] * len(points)
    for index, part in zip(*tree.query(geometries, predicate="intersects").tolist()):
        # Na linha exata da divisa há dois países; fica o primeiro, sem contar em dobro.
        if found[index] is None:
            found[index] = codes[part]
    missing = [index for index, code in enumerate(found) if code is None]
    if missing:
        nearest = tree.query_nearest(geometries[missing], max_distance=COAST_SLACK_DEGREES, all_matches=False)
        for position, part in zip(*nearest.tolist()):
            found[missing[position]] = codes[part]
    return found
