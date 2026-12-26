"""O clima: campos certos, horários certos e nada do futuro."""

import struct
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest

import weather
from climate import verdict
from app import forecast_weather  # isort: skip
from app.forecast_inputs import WEATHER, Weather  # isort: skip
from app.forecast_weather import CLOUDS, FIELDS, RAIN, READERS, STEPS, WeatherError, at_points, ranges, steps, summarize  # isort: skip

START = date(2025, 1, 1)


def index(step: int) -> str:
    names = ["PRMSL:mean sea level:anl", *(f.format(start=step - 6, end=step) for f in FIELDS), f"APCP:surface:0-{step} hour acc fcst", "HPBL:surface:x"]
    return "\n".join(f"{i + 1}:{i * 100}:d=2025010118:{name}:" for i, name in enumerate(names))


def test_ranges_pick_the_six_hour_rain() -> None:
    for step in STEPS:
        assert ranges(index(step), step) == [(100 * i, 100 * i + 99) for i in range(1, 7)]
    with pytest.raises(WeatherError, match="índice inesperado"):
        ranges(index(12), 18)


def test_points_between_the_grid_and_across_the_date_line() -> None:
    lat = np.linspace(90, -90, 361)[:, None] * np.ones(720)
    lon = np.ones((361, 1)) * np.arange(720)
    values = at_points(np.stack([lat, lon]), np.array([90.0, -90.0, 10.3, 0.0]), np.array([0.0, 12.3, -90.0, -0.25]))
    assert values[0] == pytest.approx([90, -90, 10.3, 0])
    assert values[1][1:] == pytest.approx([24.6, 540, 359.5])  # o último, entre 719 e 0


def make(rain: np.ndarray) -> Weather:
    other = np.arange(rain.size, dtype=np.float32).reshape(rain.shape)
    return Weather(START, {"temperature": other, "humidity": other + 1, "wind": other + 2, "rain": rain})


def test_past_rain_stops_at_the_forecast_for_today() -> None:
    rain = np.random.default_rng(1).choice([0, 0, 5], (60, 4)).astype(np.float32)
    d = 40
    found = dict(zip(WEATHER, make(rain).features(d).T))
    assert found["rain_next"] == pytest.approx(rain[d])
    assert found["temperature_next"] == pytest.approx(d * 4 + np.arange(4))
    assert found["rain_7"] == pytest.approx(rain[d - 7 : d].sum(0))
    assert found["rain_30"] == pytest.approx(rain[d - 30 : d].sum(0))
    for column in range(4):
        wet = np.flatnonzero(rain[:d, column] >= 1)
        assert found["dry_days"][column] == d - 1 - wet[-1]
    changed = rain.copy()
    changed[d + 1 :] = 99
    assert np.array_equal(make(rain).features(d), make(changed).features(d))


def test_no_run_of_the_final_test_is_downloaded() -> None:
    for lead in (1, 2, 3, 4):
        runs = weather.runs_for(lead)
        assert runs[0] == weather.START and runs[-1] + timedelta(days=lead) == date(2026, 12, 20)
    assert weather.path_of(runs[0], 1).parent.name == "weather" and weather.path_of(runs[0], 3).parent.name == "weather_3"


RUN = datetime(2025, 1, 1, 18, tzinfo=timezone.utc)


def fake_day(monkeypatch: pytest.MonkeyPatch, change=lambda position, answer: answer, fields: int = 24, made_for: int = 1, read_as: int = 1) -> np.ndarray:
    """Um dia inventado: 24 mensagens, cada uma só com o próprio número."""
    levels = {0: [290, 300, 310, 295], 1: [80, 30, 40, 70], 2: [3, 0, -6, 0], 3: [4, 1, 8, 0], 4: [0, 2, 0.5, 1], 5: [20, 100, 60, 0]}

    def read(message: bytes, reader):
        position = message[16]
        order, moment = position % 6, position // 6
        assert reader is READERS[order]
        end = RUN + timedelta(hours=STEPS[moment], days=made_for - 1)
        start = end - timedelta(hours=6) if reader in (RAIN, CLOUDS) else end
        return change(position, (np.full((2, 2), float(levels[order][moment])), RUN, start, end))

    monkeypatch.setattr(forecast_weather, "read_field", read)
    data = b"".join(b"GRIB" + bytes(4) + struct.pack(">Q", 17) + bytes([n]) for n in range(fields))
    return summarize(data, RUN.date(), read_as)


def test_the_day_is_summed_up_from_its_four_moments(monkeypatch: pytest.MonkeyPatch) -> None:
    found = fake_day(monkeypatch)
    assert found.shape == (7, 2, 2)
    assert found[:, 0, 0] == pytest.approx([310 - 273.15, 30, 10, 3.5, 45, 100, 0])


def test_each_day_ahead_reads_its_own_hours(monkeypatch: pytest.MonkeyPatch) -> None:
    assert steps(1) == STEPS and steps(3) == (60, 66, 72, 78)
    assert np.array_equal(fake_day(monkeypatch, made_for=3, read_as=3), fake_day(monkeypatch))
    with pytest.raises(WeatherError, match="horário"):
        fake_day(monkeypatch, made_for=3, read_as=2)


@pytest.mark.parametrize("wrong", ["run", "hour", "rain"])
def test_a_wrong_time_is_refused(monkeypatch: pytest.MonkeyPatch, wrong: str) -> None:
    def change(position: int, answer: tuple) -> tuple:
        values, run, start, end = answer
        if wrong == "run":
            run -= timedelta(hours=6)
        elif wrong == "hour" and position == 6:
            start, end = start + timedelta(hours=3), end + timedelta(hours=3)
        elif wrong == "rain" and position == 10:  # desde o começo da rodada
            start = RUN
        return values, run, start, end

    with pytest.raises(WeatherError, match="horário"):
        fake_day(monkeypatch, change)


def test_a_missing_field_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(WeatherError, match="número de campos"):
        fake_day(monkeypatch, fields=23)


def month(old: float, new: float, quiet: float = 0.0) -> dict:
    return {
        "models": {"without": {"pr_auc": old, "quiet_pr_auc": 0.1}, "with": {"pr_auc": new, "quiet_pr_auc": 0.1 + quiet}},
        "daily": {"without": [old] * 30, "with": [new] * 30},
    }


def test_the_rule_for_the_weather_needs_every_point() -> None:
    assert all(verdict([month(0.7, 0.72)] * 4).values())
    assert list(verdict([month(0.7, 0.702)] * 4).values()) == [False, True, True, True]
    assert list(verdict([month(0.7, 0.8)] * 2 + [month(0.7, 0.69)] * 2).values()) == [True, False, False, True]
    assert list(verdict([month(0.7, 0.72, -0.01)] * 4).values()) == [True, True, True, False]
