"""Dados inventados e pequenos: o que importa aqui é não olhar para o futuro e medir certo."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest
from sklearn.metrics import average_precision_score

import model
import report
from history import COLUMNS
from model import build, calibration, decide, evaluate, features, label, pr_auc, precision_at, references, rows

START = date(2026, 6, 1)
DAYS = 95


def events(seed: int = 0) -> tuple[np.ndarray, ...]:
    rng = np.random.default_rng(seed)
    cells = np.array([200 * COLUMNS, 200 * COLUMNS + 1, 200 * COLUMNS + 719, 201 * COLUMNS, 50 * COLUMNS + 300])
    active = rng.random((DAYS, len(cells))) < 0.4
    day, which = np.nonzero(active)
    return day, cells[which], rng.integers(1, 50, len(day)), rng.random(len(day)) * 100


def test_the_next_day_never_changes_the_inputs() -> None:
    day, cell, count, frp = events()
    grid = build(START, DAYS, day, cell, count, frp)
    for d in (35, 80):
        past = day <= d
        # Depois de d, tudo muda: outras detecções, em outros quadrados estudados.
        other = np.arange(d + 1, DAYS)
        changed = build(
            START, DAYS,
            np.concatenate([day[past], other]),
            np.concatenate([cell[past], np.resize(np.unique(cell), len(other))]),
            np.concatenate([count[past], np.full(len(other), 999)]),
            np.concatenate([frp[past], np.full(len(other), 999.0)]),
        )  # fmt: skip
        assert np.array_equal(changed.cells, grid.cells)
        np.testing.assert_allclose(features(changed, d), features(grid, d), atol=1e-4)
        for name, score in references(changed, d).items():
            assert np.array_equal(score, references(grid, d)[name])


def test_studied_cells_do_not_depend_on_what_came_after_training() -> None:
    late = (model.TRAIN_END - START).days + 1
    grid = build(START, DAYS, np.array([0, late]), np.array([10, 20]), np.array([1, 1]), np.array([1.0, 1.0]))
    assert grid.cells.tolist() == [10]


def test_inputs_are_what_their_names_say() -> None:
    a, b = 200 * COLUMNS, 200 * COLUMNS + 719  # vizinhos dos dois lados da linha de data
    day, cell = np.array([40, 44, 45, 45]), np.array([a, a, a, b])
    grid = build(START, DAYS, day, cell, np.array([9, 1, 3, 7]), np.array([50.0, 5.0, 2.0, 1.0]))
    row = dict(zip(model.FEATURES, features(grid, 45)[0]))
    assert (row["active_1"], row["active_3"], row["active_7"], row["active_30"]) == (1, 2, 3, 3)
    assert row["count_1"] == pytest.approx(np.log1p(3)) and row["frp_7"] == pytest.approx(np.log1p(50))
    assert (row["near_1"], row["near_7"], row["around_7"], row["days_since"]) == (1, 1, 1, 0)
    assert (row["latitude"], row["longitude"]) == (10.25, -179.75)
    assert dict(zip(model.FEATURES, features(grid, 47)[0]))["days_since"] == 2
    assert references(grid, 45)["last_7_days"][0] == pytest.approx(3 / 7)
    assert label(grid, 44).tolist() == [1, 1] and label(grid, 45).tolist() == [0, 0]


def test_periods_are_split_by_the_predicted_day() -> None:
    day, cell, count, frp = events()
    grid = build(START, DAYS, day, cell, count, frp)
    used = [grid.start + timedelta(days=d + 1) for d in rows(grid, date(2026, 8, 1), date(2026, 8, 31))]
    assert (used[0], used[-1], len(used)) == (date(2026, 8, 1), date(2026, 8, 31), 31)
    without = rows(grid, date(2026, 8, 1), date(2026, 8, 31), frozenset({date(2026, 8, 10)}))
    assert len(without) == 30 and grid.index(date(2026, 8, 10)) - 1 not in without
    assert rows(grid, START, model.TRAIN_END)[0] == model.WARM_UP - 1
    assert rows(grid, date(2026, 8, 20), date(2027, 1, 1))[-1] == DAYS - 2  # o último dia só serve de resposta


def test_ties_do_not_help_precision() -> None:
    truth = np.array([1, 1, 0, 0, 0, 0])
    assert precision_at(np.array([1, 1, 1, 1, 0, 0]), truth, 2) == 0.5
    assert precision_at(np.array([3, 2, 1, 0, 0, 0]), truth, 2) == 1.0
    assert precision_at(np.zeros(6), truth, 3) == pytest.approx(1 / 3)


def test_pr_auc_treats_ties_as_random_order() -> None:
    rng = np.random.default_rng(1)
    truth = (rng.random(400) < 0.3).astype(np.uint8)
    coarse = np.round(truth * 0.4 + rng.random(400), 1)
    draws = []
    for _ in range(3000):
        order = np.lexsort((rng.random(400), -coarse))
        hits = truth[order]
        draws.append((np.cumsum(hits) / np.arange(1, 401))[hits == 1].mean())
    assert pr_auc(coarse, truth) == pytest.approx(np.mean(draws), abs=0.002)
    fine = rng.random(400)
    assert pr_auc(fine, truth) == pytest.approx(average_precision_score(truth, fine))


def test_calibration_error() -> None:
    truth = np.array([1, 0, 1, 0])
    assert calibration(np.full(4, 0.5), truth)[0] == 0
    assert calibration(np.full(4, 0.9), truth)[0] == pytest.approx(0.4)


@pytest.mark.parametrize(
    "pr_auc, weeks, error, ratio, expected",
    [(0.56, [0.6, 0.6, 0.4], 0.01, 1.0, True), (0.54, [0.6, 0.6, 0.6], 0.01, 1.0, False),
     (0.60, [0.6, 0.4, 0.4], 0.01, 1.0, False), (0.60, [0.6] * 3, 0.03, 1.0, False), (0.60, [0.6] * 3, 0.01, 1.2, False)],
)  # fmt: skip
def test_the_rule_needs_all_three_checks(pr_auc: float, weeks: list, error: float, ratio: float, expected: bool) -> None:
    models = {name: {"pr_auc": value, "weeks": [0.5] * 3} for name, value in zip(model.REFERENCES, (0.2, 0.4, 0.5))}
    models["trees"] = {"pr_auc": pr_auc, "weeks": weeks, "calibration_error": error, "total_ratio": ratio}
    assert decide(models)["continue"] is expected
    assert decide(models)["best_reference"] == "last_30_days"


def test_evaluate_separates_quiet_cells() -> None:
    truth = np.tile(np.array([1, 0, 1, 0], np.uint8), (14, 1))
    quiet = np.tile(np.array([False, False, True, True]), (14, 1))
    perfect, blind = truth.astype(np.float32), np.full(truth.shape, 0.5, np.float32)
    result = evaluate({**dict.fromkeys(model.REFERENCES, (blind, blind)), "trees": (perfect, perfect)}, truth, quiet, [START + timedelta(days=n) for n in range(14)], START)
    assert result["models"]["trees"]["quiet_pr_auc"] == 1 and result["models"]["yesterday"]["quiet_pr_auc"] == pytest.approx(0.5, abs=0.06)
    assert result["quiet_active_share"] == 0.5 and len(result["week_starts"]) == 2
    assert result["decision"]["continue"] is True


def test_the_whole_path_runs_once_and_only_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Do arquivo ao relatório, com um mundo pequeno. O teste não pode ser repetido nem o treino refeito."""
    start, days = date(2026, 6, 1), 200
    rng = np.random.default_rng(3)
    cells = np.sort(rng.choice(360 * COLUMNS, 700, replace=False))
    active = rng.random((days, 700)) < np.linspace(0.02, 0.9, 700)
    day, which = np.nonzero(active)
    np.savez(tmp_path / "cells.npz", start=np.array(start.isoformat()), day=day.astype(np.int16), cell=cells[which],
             count=rng.integers(1, 9, len(day)), frp_max=rng.random(len(day)))  # fmt: skip
    (tmp_path / "incomplete_days.csv").write_text("day,satellite,detections,typical\n2026-07-10,N20,0,9\n2026-10-15,N21,0,9\n")
    for module in (model, report):
        monkeypatch.setattr(module, "DATA", tmp_path)
    monkeypatch.setattr(report, "OUT", tmp_path / "report")
    monkeypatch.setattr(model, "CANDIDATES", [{"max_iter": 5}])
    model.train()
    model.test()
    result = json.loads((tmp_path / "test.json").read_text())
    assert (result["first"], result["left_out"], result["days"]) == ("2026-10-01", ["2026-10-15"], 77)
    assert set(result["files"]) == {"model.pkl", "cells.npz", "incomplete_days.csv"}
    assert result["week_starts"][0] == "2026-10-01"
    report.main()  # 15/10 está incompleto: o mapa usa o dia seguinte
    assert {path.name for path in (tmp_path / "report").iterdir()} == {"maps.png", "charts.png", "results.md"}
    for step in (model.test, model.train):
        with pytest.raises(SystemExit, match="já foi usado"):
            step()


def test_weeks_follow_the_calendar_even_without_the_first_day() -> None:
    dates = [START + timedelta(days=n) for n in range(1, 21) if n not in (8, 9, 10)]  # 6, 4 e 7 dias
    truth = np.tile(np.array([1, 0], np.uint8), (len(dates), 1))
    same = {name: (truth * 1.0, truth * 1.0) for name in [*model.REFERENCES, "trees"]}
    result = evaluate(same, truth, truth >= 0, dates, START)
    assert result["week_starts"] == [START.isoformat(), (START + timedelta(days=14)).isoformat()]


def test_the_drawn_curve_agrees_with_the_number() -> None:
    rng = np.random.default_rng(5)
    truth = (rng.random(20_000) < 0.2).astype(np.int64)
    coarse = np.round(truth * 0.3 + rng.random(20_000), 1)
    found, right = report.expected_curve(coarse, truth, points=20_000)
    assert np.trapezoid(right, found) == pytest.approx(pr_auc(coarse, truth), abs=0.002)
