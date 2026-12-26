"""A rota que entrega a previsão guardada ao globo."""
from __future__ import annotations

import gzip
import json
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from itertools import accumulate

import h3.api.basic_int as h3
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import main as main_module
from app.config import CDN_FORECAST, CDN_FORECAST_MISSING
from app.forecast import pack_probability
from app.forecast_layer import CORNERS, SavedForecast, corners, encode_forecast
from app.forecast_model import load_model

MODEL = load_model()
DAY = date(2026, 12, 25)
RUN = datetime(2026, 12, 24, 18, tzinfo=timezone.utc)


def saved(values: dict[int, float], version: str = MODEL.version) -> SavedForecast:
    probability = np.zeros(len(MODEL.cells))
    for position, value in values.items():
        probability[position] = value
    return SavedForecast(version, RUN, pack_probability(probability))


def decode(numbers: list[int]) -> np.ndarray:
    """O mesmo que o site faz: somar as diferenças."""
    pairs = np.array(numbers).reshape(-1, 2)
    return np.array([list(accumulate(axis)) for axis in pairs.T]).T.reshape(-1, CORNERS, 2) / 1000


def test_each_hexagon_goes_to_its_band_and_the_low_ones_stay_out() -> None:
    values = {5: 0.0999, 10: 0.10, 20: 0.2499, 30: 0.25, 40: 0.50, 50: 0.7499, 60: 0.75, 70: 1.0}
    body = json.loads(gzip.decompress(encode_forecast(DAY, saved(values), MODEL)))
    assert (body["date"], body["weatherRun"]) == ("2026-12-25", "2026-12-24T18:00:00Z")
    bands = [decode(band) for band in body["bands"]]
    for band, positions in zip(bands, ([10, 20], [30], [40, 50], [60, 70])):
        assert len(band) == len(positions)
        for hexagon, position in zip(band, positions):
            expected = [(lon, lat) for lat, lon in h3.cell_to_boundary(int(MODEL.cells[position]))]
            assert np.allclose(hexagon, expected, atol=0.0006)


def test_the_weather_hour_is_utc_whatever_the_time_zone_of_the_database() -> None:
    there = SavedForecast(MODEL.version, RUN.astimezone(timezone(timedelta(hours=-3))), saved({}).probability)
    assert json.loads(gzip.decompress(encode_forecast(DAY, there, MODEL)))["weatherRun"] == "2026-12-24T18:00:00Z"


def test_a_hexagon_across_the_date_line_stays_in_one_piece() -> None:
    crossing = corners(h3.latlng_to_cell(66.0, 180.0, 4))
    assert np.ptp(crossing[:, 0]) < 3000


def test_a_pentagon_takes_the_same_space_as_the_others() -> None:
    pentagon = corners(h3.get_pentagons(4)[0])
    assert pentagon.shape == (CORNERS, 2) and (pentagon[-1] == pentagon[-2]).all()


def test_a_forecast_from_another_model_is_refused() -> None:
    with pytest.raises(ValueError):
        encode_forecast(DAY, saved({}, "outra"), MODEL)


@pytest.fixture
def stored(monkeypatch: pytest.MonkeyPatch) -> dict:
    found: dict = {}

    class Store:
        async def saved_forecast(self, day: date) -> SavedForecast | None:
            if "error" in found:
                raise found["error"]
            return found.get(day)

    @asynccontextmanager
    async def opened():
        yield Store(), MODEL

    monkeypatch.setattr(main_module, "open_forecast", opened)
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.delenv("FORECAST_LAYER", raising=False)
    return found


def ask(day: date):
    with TestClient(main_module.app) as client:
        return client.get("/api/previsao", params={"date": day.isoformat()})


def test_the_route_tells_a_stored_day_from_a_missing_one(stored: dict) -> None:
    today = datetime.now(timezone.utc).date()
    stored[today] = saved({10: 0.9})
    found, missing = ask(today), ask(today - timedelta(days=1))
    assert found.status_code == missing.status_code == 200
    assert [len(band) for band in found.json()["bands"]] == [0, 0, 0, 2 * CORNERS]
    assert found.headers["Vercel-CDN-Cache-Control"] == CDN_FORECAST
    assert missing.json()["bands"] is None
    # A de hoje pode sair daqui a pouco: a falta dela vale um minuto.
    assert missing.headers["Vercel-CDN-Cache-Control"] == CDN_FORECAST_MISSING
    assert ask(today - timedelta(days=30)).status_code == 422


def test_a_failure_is_not_a_missing_forecast_and_gives_no_details(stored: dict) -> None:
    stored["error"] = RuntimeError("postgres://segredo")
    response = ask(datetime.now(timezone.utc).date())
    assert response.status_code == 503 and "segredo" not in response.text
    assert "Vercel-CDN-Cache-Control" not in response.headers


@pytest.mark.parametrize(("place", "status"), [("production", 404), (None, 404), ("preview", 200)])
def test_until_the_final_test_only_the_preview_shows_it(
    stored: dict, monkeypatch: pytest.MonkeyPatch, place: str | None, status: int
) -> None:
    monkeypatch.delenv("VERCEL_ENV")
    if place:
        monkeypatch.setenv("VERCEL_ENV", place)
    assert ask(datetime.now(timezone.utc).date()).status_code == status
