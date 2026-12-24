"""Monta a resposta de ``/api/focos``: GeoJSON mundial, já comprimido."""
from __future__ import annotations

import gzip
import json
import logging
from datetime import datetime
from functools import lru_cache

from .firms import Detection, read_stored
from .frp import frp_band
from .ranking import summarize

logger = logging.getLogger(__name__)

# Versão da resposta guardada no banco (``ready_days``). Aumentar sempre que a resposta mudar, seja
# no formato, nas faixas de FRP, na conta por país ou nas fronteiras: as antigas deixam de valer e o job as refaz.
# ``test_ready.py`` falha se a resposta mudar e a versão não.
RESPONSE_VERSION = 1


# Os horários se repetem: ~100 mil detecções por dia em no máximo 1.440 minutos.
@lru_cache(maxsize=4096)
def _utc(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def feature(detection: Detection) -> dict:
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [detection.longitude, detection.latitude]},
        "properties": {
            "frp": detection.frp,
            "frpBand": frp_band(detection.frp),
            "satellite": detection.satellite,
            "dayNight": detection.daynight,
            "confidence": detection.confidence,
            "acquiredAt": _utc(detection.acquired_at),
        },
    }


def _countries(detections: list[Detection]) -> dict | None:
    """Sem a contagem por país, o mapa e o resto da resposta seguem normais."""
    try:
        return summarize(detections)
    except Exception as exc:  # noqa: BLE001
        logger.warning("contagem por país indisponível: %s", exc.__class__.__name__)
        return None


def encode(
    detections: list[Detection], *, invalid: int, generated_at: datetime, need_countries: bool = False
) -> bytes:
    """Um dia mundial tem ~20 MB em JSON e ~1,2 MB em gzip (medido em 2026-12-22).

    Guardar e enviar só o gzip poupa memória e mantém a resposta abaixo dos 4,5 MB
    que a Vercel aceita por função. Com ``need_countries``, falhar na contagem por país é erro.
    """
    last = max((detection.acquired_at for detection in detections), default=None)
    body = {
        "type": "FeatureCollection",
        "meta": {
            "source": "NASA FIRMS",
            "generatedAt": _utc(generated_at),
            "lastDetectionAt": _utc(last) if last else None,
            "total": len(detections),
            "invalid": invalid,
            "countries": summarize(detections) if need_countries else _countries(detections),
        },
        "features": [feature(detection) for detection in detections],
    }
    return gzip.compress(json.dumps(body, separators=(",", ":")).encode(), 6)


def ready_body(raw: dict[str, bytes], fetched_at: datetime) -> bytes:
    """A resposta que ``/api/focos`` montaria a partir destes CSV. Guardada, ela não pode vir sem os países."""
    detections, invalid = read_stored(raw)
    return encode(detections, invalid=invalid, generated_at=fetched_at, need_countries=True)
