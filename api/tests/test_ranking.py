from __future__ import annotations

import gzip
import json
from datetime import datetime, timezone

import pytest

from app import geojson
from app.firms import Detection
from app.ranking import summarize

NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
CUIABA = (-56.1, -15.6)
PARIS = (2.35, 48.86)
OSLO = (10.75, 59.91)
CENTRAL_AFRICA = (20.5, 6.5)
KILAUEA = (-155.27, 19.41)
AUSTRALIA = (131.4, -29.93)
SEA = (-30.5, 0.5)


def spot(place: tuple[float, float], frp: float = 1.0) -> Detection:
    return Detection(
        longitude=place[0], latitude=place[1], frp=frp, satellite="N20", confidence="n", daynight="D", acquired_at=NOW
    )


def test_ranking_and_extremes() -> None:
    result = summarize(
        [spot(CUIABA)] * 3
        + [spot(CENTRAL_AFRICA)] * 2
        + [spot(PARIS, 90.0), spot(OSLO), spot(KILAUEA), spot(AUSTRALIA), spot(SEA), spot(SEA)]
    )
    assert result is not None
    assert result["count"] == 6
    assert result["outside"] == 2
    # Só cinco; empatados saem sempre na mesma ordem (AUS, FRA, NOR antes de USA).
    assert [(row["pt"], row["total"]) for row in result["ranking"]] == [
        ("Brasil", 3),
        ("República Centro-Africana", 2),
        ("Austrália", 1),
        ("França", 1),
        ("Noruega", 1),
    ]
    assert result["strongest"] == {"en": "France", "pt": "França"}
    assert result["north"] == {"latitude": 59.91, "country": {"en": "Norway", "pt": "Noruega"}}
    assert result["south"] == {"latitude": -29.93, "country": {"en": "Australia", "pt": "Austrália"}}
    assert result["square"] == {"total": 3, "country": {"en": "Brazil", "pt": "Brasil"}}


def test_far_from_any_country_is_said_and_not_guessed() -> None:
    result = summarize([spot(SEA)])
    assert result is not None
    assert (result["count"], result["outside"], result["ranking"], result["strongest"]) == (0, 1, [], None)
    assert result["north"]["country"] is None and result["square"] == {"total": 1, "country": None}


def test_ties_between_countries_have_no_winner() -> None:
    result = summarize([spot(CUIABA, 5.0), spot(PARIS, 5.0), spot(OSLO)])
    assert result is not None and result["strongest"] is None
    # Dois países no mesmo quadrado de 1 grau: Foz do Iguaçu e Ciudad del Este.
    border = summarize([spot((-54.50, -25.50)), spot((-54.80, -25.50))])
    assert border is not None
    assert border["count"] == 2 and border["square"] == {"total": 2, "country": None}


def test_no_detections() -> None:
    assert summarize([]) is None


def test_a_failed_count_does_not_take_the_detections_down(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(_: list[Detection]) -> dict:
        raise OSError("sem o arquivo")

    monkeypatch.setattr(geojson, "summarize", broken)
    body = json.loads(gzip.decompress(geojson.encode([spot(CUIABA)], invalid=0, generated_at=NOW)))
    assert body["meta"]["countries"] is None
    assert len(body["features"]) == 1
