"""Trajetórias: sem rede. As órbitas são respostas reais do CelesTrak de 2026-12-23."""
from __future__ import annotations

import gzip
import json
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app import orbits
from app.config import SATELLITES
from app.firms import parse_csv

FIXTURES = Path(__file__).parent / "fixtures"
FILES = {"N20": "celestrak_noaa20.json", "N21": "celestrak_noaa21.json"}
TEXT = {name: (FIXTURES / file).read_text(encoding="utf-8") for name, file in FILES.items()}
DAY = date(2026, 12, 22)


@pytest.fixture(autouse=True)
def _no_age_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    # As órbitas do teste envelhecem; o limite tem o teste dele.
    monkeypatch.setattr(orbits, "ORBIT_MAX_AGE_DAYS", 36500)


def parsed() -> dict:
    return {name: orbits.parse_orbit(TEXT[name], number) for name, number in SATELLITES.items()}


def distance_km(a: list[float], b: list[float]) -> float:
    (lon1, lat1), (lon2, lat2) = ([math.radians(value) for value in point] for point in (a, b))
    cosine = math.sin(lat1) * math.sin(lat2) + math.cos(lat1) * math.cos(lat2) * math.cos(lon1 - lon2)
    return 6371 * math.acos(max(-1.0, min(1.0, cosine)))


def test_a_day_covers_one_orbit_before_and_the_turn_of_midnight() -> None:
    body = json.loads(gzip.decompress(orbits.encode_day(parsed(), DAY)))
    assert (body["date"], body["start"], body["stepSeconds"]) == ("2026-12-22", "2026-12-21T22:15:00Z", 60)
    for track in body["tracks"].values():
        assert len(track) == 105 + 1440 + 15 + 1
        assert max(abs(lat) for _, lat in track) == pytest.approx(81.3, abs=0.3)
        assert all(-180 <= lon <= 180 for lon, _ in track)
        steps = [distance_km(a, b) for a, b in zip(track, track[1:])]
        # Cerca de 6,6 km/s no chão, sem saltos.
        assert 370 < min(steps) and max(steps) < 430


def test_real_detections_were_under_the_satellite() -> None:
    for name, sample in (("N20", "firms_noaa20_sample.csv"), ("N21", "firms_noaa21_sample.csv")):
        detections, _ = parse_csv((FIXTURES / sample).read_text(encoding="utf-8"))
        assert detections
        for detection in detections:
            position = orbits.ground_track(parsed()[name], detection.acquired_at + timedelta(seconds=30), 1)[0]
            # Meia faixa do VIIRS (1.530 km) mais o avanço dentro do bloco de imagem.
            assert distance_km(position, [detection.longitude, detection.latitude]) < 1900


@pytest.mark.parametrize("text", ["No GP data found", "[]", "{}", '[{"EPOCH": "x"}]', "[1]"])
def test_an_unexpected_answer_is_a_failure(text: str) -> None:
    with pytest.raises(orbits.OrbitError):
        orbits.parse_orbit(text, 43013)


def test_a_wrong_satellite_or_an_old_orbit_is_a_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(orbits.OrbitError, match="inesperado"):
        orbits.parse_orbit(TEXT["N21"], 43013)
    old = json.loads(TEXT["N20"])
    old[0]["EPOCH"] = (datetime.now(timezone.utc) - timedelta(days=20)).strftime("%Y-%m-%dT%H:%M:%S.%f")
    monkeypatch.setattr(orbits, "ORBIT_MAX_AGE_DAYS", 14)
    with pytest.raises(orbits.OrbitError, match="antiga"):
        orbits.parse_orbit(json.dumps(old), 43013)


def use_celestrak(monkeypatch: pytest.MonkeyPatch, status: int = 200) -> list[str]:
    calls: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        name = {str(number): name for name, number in SATELLITES.items()}[request.url.params["CATNR"]]
        return httpx.Response(status, text=TEXT[name])

    real = httpx.AsyncClient
    monkeypatch.setattr(orbits.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(answer), **kw))
    return calls


def test_many_days_and_visits_ask_celestrak_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = use_celestrak(monkeypatch)
    today = datetime.now(timezone.utc).date()
    with TestClient(main_module.app) as client:
        for age in (0, 0, 3, 29):
            response = client.get("/api/trajetorias", params={"date": (today - timedelta(days=age)).isoformat()})
            assert response.status_code == 200
            assert response.json()["date"] == (today - timedelta(days=age)).isoformat()
            assert "s-maxage=21600" in response.headers["Vercel-CDN-Cache-Control"]
    assert len(calls) == 2
    assert all(call.startswith("https://celestrak.org/NORAD/elements/gp.php?CATNR=") for call in calls)


def test_a_failure_answers_503_without_details_or_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = use_celestrak(monkeypatch, status=403)
    params = {"date": datetime.now(timezone.utc).date().isoformat()}
    with TestClient(main_module.app) as client:
        answers = [client.get("/api/trajetorias", params=params) for _ in range(3)]
        assert client.get("/api/health").status_code == 200
    assert [answer.status_code for answer in answers] == [503] * 3
    assert "Vercel-CDN-Cache-Control" not in answers[0].headers
    assert "celestrak" not in answers[0].text.lower()
    assert len(calls) == 2


@pytest.mark.parametrize("params", [{}, {"date": "22122026"}, {"date": "2020-01-01"}])
def test_dates_follow_the_same_rule_as_detections(params: dict) -> None:
    with TestClient(main_module.app) as client:
        assert client.get("/api/trajetorias", params=params).status_code == 422


@pytest.mark.parametrize("value", ["nan", "inf"])
def test_an_invalid_number_in_the_orbit_is_a_failure(value: str) -> None:
    broken = json.loads(TEXT["N20"])
    broken[0]["MEAN_MOTION"] = value
    with pytest.raises(orbits.OrbitError):
        orbits.encode_day({"N20": orbits.parse_orbit(json.dumps(broken), 43013)}, DAY)
