"""O modelo congelado e as entradas: o servidor tem de repetir o treino."""
from __future__ import annotations

from datetime import date, timedelta

import h3.api.basic_int as h3
import numpy as np
import pytest

from app.forecast_inputs import CLOUDY, DAILY, NAMES, Weather, build, hex_of, inputs
from app import forecast_weather
from app.forecast_model import Model, Trees, load_model, path_for, save

START = date(2024, 12, 21)
CELLS = np.array(sorted(h3.grid_disk(hex_of(-10.0, -55.0), 3)), np.int64)


def made_up(days: int):
    rng = np.random.default_rng(3)
    day, cell = np.nonzero(rng.random((days, len(CELLS))) < 0.3)
    detections = day, CELLS[cell], rng.integers(1, 50, len(day)), rng.random(len(day)).astype(np.float32) * 90
    weather = {name: np.round(rng.random((days, len(CELLS))) * 40, 2).astype(np.float32) for name in DAILY + CLOUDY}
    weather["rain"][rng.random(weather["rain"].shape) < 0.7] = 0
    return detections, weather


def test_sixty_one_days_give_the_same_inputs_as_the_whole_history() -> None:
    (day, cell, count, frp), weather = made_up(600)
    d, first = 599, 599 - 60
    whole = inputs(build(START, 600, day, cell, count, frp, CELLS), Weather(START, weather), d)
    late, begin = day >= first, START + timedelta(days=first)
    grid = build(begin, 61, day[late] - first, cell[late], count[late], frp[late], CELLS)
    grid.earlier = np.array([(cell[~late] == one).sum() for one in CELLS])
    grid.earlier_days = first
    short = inputs(grid, Weather(begin, {name: values[first:] for name, values in weather.items()}), 60)
    assert np.array_equal(whole, short)


def test_a_tree_goes_left_when_equal_and_leaves_stay_put() -> None:
    trees = Trees(
        feature=np.array([[1, 0, 0]], np.uint8), threshold=np.array([[2.0, 0, 0]]),
        left=np.array([[1, 1, 2]], np.uint8), right=np.array([[2, 1, 2]], np.uint8), value=np.array([[0.0, -1.0, 3.0]]),
    )  # fmt: skip
    found = trees.score(np.array([[9, 2.0], [9, 2.1]]))
    assert found == pytest.approx([1 / (1 + np.e), 1 / (1 + np.exp(-3))])
    with pytest.raises(ValueError, match="sem valor"):
        trees.score(np.array([[np.nan, 1.0]]))


def test_the_probability_goes_through_the_calibration() -> None:
    # Uma folha só por lado: as notas são 1/(1+e) = 0,27, 0,5 e 0,73.
    trees = Trees(
        feature=np.array([[0, 0, 0, 0, 0]], np.uint8), threshold=np.array([[1.0, 0, 2.0, 0, 0]]),
        left=np.array([[1, 1, 3, 3, 4]], np.uint8), right=np.array([[2, 1, 4, 3, 4]], np.uint8),
        value=np.array([[0.0, -1.0, 0.0, 0.0, 1.0]]),
    )  # fmt: skip
    points = np.array([0.4, 0.6]), np.array([0.1, 0.3])
    model = Model("x", trees, *points, CELLS, START, START, np.zeros(len(CELLS)))
    assert model.probability(np.array([[1.0], [2.0], [3.0]])) == pytest.approx([0.1, 0.2, 0.3])


def test_the_weather_keeps_two_decimals_and_the_order(monkeypatch: pytest.MonkeyPatch) -> None:
    fields = np.arange(1, 8)[:, None, None] * 1.23456 * np.ones((7, 361, 720))
    monkeypatch.setattr(forecast_weather, "summarize", lambda data, run, lead: fields)
    found = forecast_weather.weather_of(b"", START, np.array([10.3, -45.0]), np.array([-60.2, 179.9]))
    assert found.dtype == np.float32 and found.shape == (len(DAILY + CLOUDY), 2)
    assert np.array_equal(found[:, 0], np.array([1.23, 2.47, 3.7, 4.94, 6.17, 7.41, 8.64], np.float32))


def test_the_frozen_model_is_whole_and_stops_before_the_final_test() -> None:
    model = load_model()
    assert (model.first_day, model.last_day, model.version) == (START, date(2026, 12, 20), "2026-12-20")
    assert (np.diff(model.cells) > 0).all() and all(h3.get_resolution(int(cell)) == 4 for cell in model.cells[::5000])
    assert model.active_days.shape == model.cells.shape and 1 <= model.active_days.max() <= 730
    assert model.trees.feature.shape[0] == 200 and model.trees.feature.max() < len(NAMES)
    quiet, busy = np.zeros((1, len(NAMES))), np.zeros((1, len(NAMES)))
    quiet[0, NAMES.index("days_since")] = 60
    for name, value in {"active_1": 1, "active_3": 3, "active_7": 7, "active_14": 14, "active_30": 30, "count_1": 3, "count_7": 20, "count_30": 90}.items():
        busy[0, NAMES.index(name)] = value
    # Um lugar inventado, sem clima real: basta que o modelo separe bem o parado do ativo.
    assert 0 <= model.probability(quiet)[0] < 0.1 < 0.5 < model.probability(busy)[0] <= 1


def test_the_models_of_the_next_days_share_hexagons_and_stop_before_the_final_test() -> None:
    today = load_model()
    for lead in (2, 3, 4):
        model = load_model(path_for(lead))
        assert (model.version, model.first_day, model.last_day) == (f"2026-12-20+{lead}", today.first_day, today.last_day)
        assert np.array_equal(model.cells, today.cells) and np.array_equal(model.active_days, today.active_days)
        assert model.trees.feature.shape[0] == 200 and not np.array_equal(model.trees.value[0], today.trees.value[0])


def test_a_model_with_other_inputs_is_refused(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    save(load_model(), tmp_path / "same.npz")
    assert np.array_equal(load_model(tmp_path / "same.npz").trees.value, load_model().trees.value)
    monkeypatch.setattr("app.forecast_model.NAMES", [*NAMES[1:], NAMES[0]])
    with pytest.raises(ValueError, match="outras entradas"):
        load_model(tmp_path / "same.npz")
