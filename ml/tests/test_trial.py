"""A conta que gera os números dos relatórios, com hexágonos e dias inventados."""

import sys
from datetime import date
from types import SimpleNamespace

import h3.api.basic_int as h3
import numpy as np
import pytest
from sklearn.linear_model import LogisticRegression

import climate
from climate import sample, trial
from app.forecast_inputs import build, features, hex_of  # isort: skip


class Simple(LogisticRegression):
    """No lugar do LightGBM, que no macOS só abre com ``find_openmp``. Aqui importa a conta em volta."""

    def __init__(self, **_: object) -> None:
        super().__init__(max_iter=200)

    @property
    def booster_(self) -> SimpleNamespace:
        return SimpleNamespace(feature_importance=lambda _: np.abs(self.coef_[0]))


START, DAYS, MONTH = date(2024, 12, 21), 500, "2026-02"


@pytest.fixture(scope="module")
def grid():
    rng = np.random.default_rng(5)
    cells = np.array(sorted(h3.grid_disk(hex_of(-10.0, -55.0), 3)), dtype=np.int64)
    often = rng.random(len(cells)) * 0.8
    day, cell = np.nonzero(rng.random((DAYS, len(cells))) < often)
    ones = np.ones(len(day), np.float32)
    return build(START, DAYS, day, cells[cell], ones, ones, cells)


def test_the_answer_is_the_next_day(grid) -> None:
    days = [40, 41, 90]
    x, y = sample(grid, lambda d: np.full((len(grid.cells), 1), d), days, 10**9)
    assert x[:, 0].tolist() == np.repeat(days, len(grid.cells)).tolist()
    assert np.array_equal(y, np.concatenate([grid.active[d + 1] for d in days]))


def test_each_seed_draws_its_own_rows(grid) -> None:
    def rows_of(seed: int) -> list:
        columns = lambda d: np.arange(len(grid.cells))[:, None] + d * 1000  # noqa: E731
        return sample(grid, columns, [40, 41, 42], 50, seed)[0][:, 0].tolist()

    assert rows_of(1) == rows_of(1) != rows_of(2)


def test_seeds_are_averaged_and_days_stay_in_order(grid, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "lightgbm", SimpleNamespace(LGBMClassifier=Simple))
    monkeypatch.setattr(climate, "ROWS_FOR_TRAINING", 6_000)
    monkeypatch.setattr(climate, "incomplete", lambda: frozenset())
    names = [str(n) for n in range(21)]

    def go(*seeds: int) -> dict:
        return trial(MONTH, grid, lambda d: features(grid, d), names, {"few": 5, "all": 21}, seeds)

    together, alone = go(1, 2), [go(1), go(2)]
    assert alone[0]["seeds"]["all"] != alone[1]["seeds"]["all"]
    for name in ("few", "all"):
        assert together["seeds"][name] == [one["seeds"][name][0] for one in alone]
        for key, value in together["models"][name].items():
            assert value == pytest.approx(np.mean([one["models"][name][key] for one in alone]))
        assert together["daily"][name] == pytest.approx(np.mean([one["daily"][name] for one in alone], axis=0))
    # Dias em ordem: a nota de um dia inventado para ser perfeito aparece no lugar dele.
    first = grid.index(date(2026, 2, 1)) - 1
    perfect = first + 3

    def told(d: int) -> np.ndarray:
        return (grid.active[d + 1] if d == perfect or d < first else np.zeros(len(grid.cells)))[:, None].astype(np.float32)

    daily = trial(MONTH, grid, told, ["answer"], {"told": 1}, (1,))["daily"]["told"]
    assert len(daily) == 28 and daily[3] == pytest.approx(1) and max(daily[:3] + daily[4:]) < 0.99
