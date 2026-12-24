"""As entradas novas: contas certas e nada do futuro."""

from datetime import date

import numpy as np
import pytest

from inputs import verdict
from app.forecast_inputs import (  # isort: skip
    CLOUDS, FEATURES, HISTORY, NAMES, WEATHER, Weather, build, clouds, dry_air, features, hex_of, history, inputs,
)  # fmt: skip

START = date(2024, 12, 21)
DAYS = 420
CELLS = np.array(sorted(hex_of(*place) for place in ((-10.0, -55.0), (-10.0, -54.2))), dtype=np.int64)


def make(seed: int = 1, until: int = DAYS):
    """Detecções e clima inventados; depois do dia ``until``, tudo muda."""
    rng, other = np.random.default_rng(seed), np.random.default_rng(99)
    days, cells = np.nonzero(rng.random((DAYS, 2)) < 0.4)
    late, late_cells = np.nonzero(other.random((DAYS, 2)) < 0.9)
    day = np.concatenate([days[days <= until], late[late > until]])
    cell = np.concatenate([cells[days <= until], late_cells[late > until]])
    ones = np.ones(len(day), np.float32)
    grid = build(START, DAYS, day, CELLS[cell], ones, ones, CELLS)
    values = {}
    for name in ("temperature", "humidity", "wind", "rain", "cloud_mean", "cloud_max", "cloud_min"):
        field = rng.random((DAYS, 2)).astype(np.float32) * 40
        field[until + 1 :] = 77
        values[name] = field
    return grid, Weather(START, values)


@pytest.mark.parametrize("d", [40, 380])
def test_nothing_after_the_day_changes_the_inputs(d: int) -> None:
    (grid, weather), (changed, changed_weather) = make(), make(until=d)
    assert not np.array_equal(grid.active, changed.active)
    assert np.array_equal(history(grid, weather, d), history(changed, changed_weather, d))
    assert np.array_equal(clouds(weather, d), clouds(changed_weather, d))


def test_history_is_what_its_names_say() -> None:
    grid, weather = make()
    d = 380
    found = dict(zip(HISTORY, history(grid, weather, d).T))
    assert found["often_60"] == pytest.approx(grid.active[d - 59 : d + 1].mean(0))
    assert found["often_always"] == pytest.approx(grid.active[: d + 1].mean(0))
    values = weather.values
    assert found["dry_air_next"] == pytest.approx(dry_air(values["temperature"][d], values["humidity"][d]), rel=1e-5)
    assert found["humidity_7"] == pytest.approx(values["humidity"][d - 7 : d].mean(0))
    assert found["temperature_7"] == pytest.approx(weather.values["temperature"][d - 7 : d].mean(0))


def test_dry_air_against_a_known_value() -> None:
    assert dry_air(np.array(30.0), np.array(50.0)) == pytest.approx(2.12, abs=0.01)
    assert dry_air(np.array(30.0), np.array(100.0)) == 0


def test_clouds_for_tomorrow_today_and_the_week() -> None:
    _, weather = make()
    mean, d = weather.values["cloud_mean"], 100
    found = dict(zip(CLOUDS, clouds(weather, d).T))
    assert found["cloud_next"] == pytest.approx(mean[d])
    assert found["cloud_next_max"] == pytest.approx(weather.values["cloud_max"][d])
    assert found["cloud_next_min"] == pytest.approx(weather.values["cloud_min"][d])
    assert found["cloud_today"] == pytest.approx(mean[d - 1])
    assert found["cloud_7"] == pytest.approx(mean[d - 7 : d].mean(0))


def test_every_input_has_a_name() -> None:
    grid, weather = make()
    parts = [features(grid, 100), weather.features(100), clouds(weather, 100), history(grid, weather, 100)]
    assert [part.shape[1] for part in parts] == [len(FEATURES), len(WEATHER), len(CLOUDS), len(HISTORY)]
    assert np.array_equal(inputs(grid, weather, 100), np.concatenate(parts, axis=1))
    assert len(set(NAMES)) == len(NAMES) == 38


def test_the_rule_needs_every_point() -> None:
    def month(new: float, quiet: float) -> dict:
        return {"models": {"a": {"pr_auc": 0.7, "quiet_pr_auc": 0.1}, "b": {"pr_auc": new, "quiet_pr_auc": quiet}}}

    assert list(verdict([month(0.703, 0.1)] * 4, "a", "b").values()) == [True, True, True]
    assert list(verdict([month(0.701, 0.1)] * 4, "a", "b").values()) == [False, True, True]
    assert list(verdict([month(0.75, 0.1)] * 2 + [month(0.69, 0.1)] * 2, "a", "b").values()) == [True, False, True]
    assert list(verdict([month(0.703, 0.09)] * 4, "a", "b").values()) == [True, True, False]
