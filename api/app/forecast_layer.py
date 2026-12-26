"""A previsão guardada, no formato que o globo desenha. Só lê: quem grava é o job diário."""
from __future__ import annotations

import gzip
import json
from dataclasses import dataclass
from datetime import date, datetime, timezone

import numpy as np

from .forecast import unpack_probability
from .forecast_model import Model

# Onde começa cada faixa da legenda (``FORECAST_BANDS`` no site). Abaixo da primeira, sem cor.
BANDS = (0.10, 0.25, 0.50, 0.75)
CORNERS = 6
# Milésimos de grau, cerca de 110 m: um hexágono tem uns 45 km de largura.
SCALE = 1000


@dataclass(frozen=True)
class SavedForecast:
    model_version: str
    weather_run: datetime
    probability: bytes
    lead: int  # quantos dias depois do último dia completo


def corners(cell: int) -> np.ndarray:
    """[canto, (longitude, latitude)] em milésimos de grau, sem o salto de 180 para -180."""
    import h3.api.basic_int as h3

    points = np.array([(lon, lat) for lat, lon in h3.cell_to_boundary(cell)])
    points[:, 0] = (points[:, 0] - points[0, 0] + 180) % 360 - 180 + points[0, 0]
    # A grade tem 12 pentágonos: o último canto se repete, e todos ocupam o mesmo espaço na lista.
    points = np.vstack([points, *[points[-1:]] * (CORNERS - len(points))])
    return np.round(points * SCALE).astype(np.int64)


def outline(cells: np.ndarray) -> list[int]:
    """Os cantos em sequência, cada um como a diferença para o anterior: números pequenos, resposta menor."""
    if not len(cells):
        return []
    return np.diff(np.vstack([corners(int(cell)) for cell in cells]), axis=0, prepend=0).ravel().tolist()


def encode_forecast(day: date, saved: SavedForecast | None, model: Model) -> bytes:
    """JSON em gzip, para o dia previsto ``day``. Sem previsão guardada, ``bands`` é nulo: nada é inventado.

    ``model``: o de hoje. Os dos próximos dias têm os mesmos hexágonos, na mesma ordem."""
    if saved is None:
        return _pack({"date": day.isoformat(), "weatherRun": None, "bands": None})
    probability = unpack_probability(saved.probability)
    if saved.model_version != f"{model.version}+{saved.lead}" or len(probability) != len(model.cells):
        # A ordem dos hexágonos é a do modelo que fez a conta.
        raise ValueError("previsão de outro modelo")
    band = np.searchsorted(BANDS, probability, side="right")
    run = saved.weather_run.astimezone(timezone.utc)  # o banco pode devolver outro fuso
    bands = [outline(model.cells[band == n]) for n in range(1, len(BANDS) + 1)]
    return _pack({"date": day.isoformat(), "weatherRun": run.strftime("%Y-%m-%dT%H:%M:%SZ"), "bands": bands})


def _pack(body: dict) -> bytes:
    return gzip.compress(json.dumps(body, separators=(",", ":")).encode(), 6, mtime=0)
