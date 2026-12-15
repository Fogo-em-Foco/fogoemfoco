"""Filtro Brasil com a malha oficial do IBGE (apoio cartográfico, não fonte de fogo)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

MESH_PATH = Path(__file__).resolve().parent.parent / "data" / "brasil.geojson"

STATE_CODES = {
    "11": "RO", "12": "AC", "13": "AM", "14": "RR", "15": "PA", "16": "AP", "17": "TO",
    "21": "MA", "22": "PI", "23": "CE", "24": "RN", "25": "PB", "26": "PE", "27": "AL",
    "28": "SE", "29": "BA", "31": "MG", "32": "ES", "33": "RJ", "35": "SP", "41": "PR",
    "42": "SC", "43": "RS", "50": "MS", "51": "MT", "52": "GO", "53": "DF",
}


@dataclass(frozen=True)
class Shape:
    state: str
    bbox: tuple[float, float, float, float]  # min_lon, min_lat, max_lon, max_lat
    outer: list[tuple[float, float]]
    holes: list[list[tuple[float, float]]]


def _rings(geometry: dict) -> list[list[list[tuple[float, float]]]]:
    """Normaliza Polygon/MultiPolygon em uma lista de polígonos com anéis."""
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiPolygon":
        return geometry["coordinates"]
    return []


def _bbox(ring: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    xs = [point[0] for point in ring]
    ys = [point[1] for point in ring]
    return min(xs), min(ys), max(xs), max(ys)


def _inside_ring(lon: float, lat: float, ring: list[tuple[float, float]]) -> bool:
    """Ray casting. Usa coordenadas [lon, lat] como no GeoJSON."""
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


class BrazilMask:
    """Máscara carregada uma vez; consulta barata por ponto."""

    def __init__(self, shapes: list[Shape]) -> None:
        self.shapes = shapes

    @classmethod
    def load(cls, path: Path = MESH_PATH) -> "BrazilMask":
        data = json.loads(path.read_text(encoding="utf-8"))
        shapes: list[Shape] = []
        for feature in data["features"]:
            code = str(feature["properties"].get("codarea", ""))
            state = STATE_CODES.get(code, code or "BR")
            for polygon in _rings(feature["geometry"]):
                if not polygon:
                    continue
                outer = [(point[0], point[1]) for point in polygon[0]]
                holes = [[(p[0], p[1]) for p in ring] for ring in polygon[1:]]
                shapes.append(Shape(state=state, bbox=_bbox(outer), outer=outer, holes=holes))
        return cls(shapes)

    def locate(self, lon: float, lat: float) -> str | None:
        for shape in self.shapes:
            min_lon, min_lat, max_lon, max_lat = shape.bbox
            if not (min_lon <= lon <= max_lon and min_lat <= lat <= max_lat):
                continue
            if not _inside_ring(lon, lat, shape.outer):
                continue
            if any(_inside_ring(lon, lat, hole) for hole in shape.holes):
                continue
            return shape.state
        return None
