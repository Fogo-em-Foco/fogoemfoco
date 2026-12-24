"""Compara modelos nos hexágonos H3, em quatro meses de épocas diferentes do ano.

    uv run python compare.py 2026-02    # um mês; também 2026-05, 2026-08 e 2026-11
    uv run python compare.py            # junta os meses já calculados

Cada mês é previsto por um modelo que só viu o que veio antes: treina até dois meses antes,
calibra no mês anterior. São meses de ajuste, que servem para escolher; a nota final virá de
dias que ninguém analisou, a partir de 2026-12-21.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from hexes import load
from history import DATA
from model import SEED, calibration, incomplete, pr_auc, precision_at
from app.forecast_inputs import Hexes, features  # isort: skip

MONTHS = ["2026-02", "2026-05", "2026-08", "2026-11"]
REFERENCES = {"yesterday": 1, "last_7_days": 7, "last_30_days": 30}
WARM_UP = 30
ROWS_FOR_TRAINING = 4_000_000
THREADS = 5

LIGHTGBM = {
    "lightgbm_31": {"learning_rate": 0.1, "num_leaves": 31, "n_estimators": 200},
    "lightgbm_63": {"learning_rate": 0.1, "num_leaves": 63, "n_estimators": 300},
    "lightgbm_127": {"learning_rate": 0.05, "num_leaves": 127, "n_estimators": 400},
}


def periods(month: str) -> tuple[date, date, date, date]:
    """(fim do treino, início e fim da calibração, fim do mês previsto); o mês começa no dia seguinte à calibração."""
    first = date.fromisoformat(f"{month}-01")
    calibrate_end = first - timedelta(days=1)
    calibrate_start = calibrate_end.replace(day=1)
    end = (first + timedelta(days=31)).replace(day=1) - timedelta(days=1)
    return calibrate_start - timedelta(days=1), calibrate_start, calibrate_end, end


def rows(grid: Hexes, first: date, last: date, skip: frozenset[date]) -> list[int]:
    """Dias D cujo dia seguinte está em [first, last] e tem os dois satélites completos."""
    span = range(max(grid.index(first) - 1, WARM_UP - 1), min(grid.index(last), len(grid.active) - 1))
    return [d for d in span if grid.start + timedelta(days=d + 1) not in skip]


def sample(grid: Hexes, days: list[int], limit: int) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(SEED)
    share = min(1.0, limit / (len(days) * len(grid.cells)))
    x, y = [], []
    for d in days:
        keep = rng.random(len(grid.cells)) < share
        x.append(features(grid, d)[keep])
        y.append(grid.active[d + 1][keep])
    return np.concatenate(x), np.concatenate(y)


def candidates() -> dict:
    from lightgbm import LGBMClassifier

    return {
        "logistic": make_pipeline(StandardScaler(), LogisticRegression(max_iter=300)),
        "scikit_learn": HistGradientBoostingClassifier(learning_rate=0.05, max_leaf_nodes=127, max_iter=400, early_stopping=False, random_state=SEED),
        **{
            name: LGBMClassifier(**params, max_bin=255, random_state=SEED, n_jobs=THREADS, deterministic=True, force_col_wise=True, verbose=-1)
            for name, params in LIGHTGBM.items()
        },
    }


def measure(rank: np.ndarray, score: np.ndarray, truth: np.ndarray, quiet: np.ndarray) -> dict:
    """``rank`` ordena; ``score`` é a probabilidade. Tudo em [dia, hexágono]."""
    error, _ = calibration(score.ravel(), truth.ravel())
    return {
        "pr_auc": pr_auc(rank.ravel(), truth.ravel()),
        "top": float(np.mean([precision_at(s, t) for s, t in zip(rank, truth)])),
        "calibration_error": error,
        "total_ratio": float(score.sum() / truth.sum()),
        "quiet_pr_auc": pr_auc(rank[quiet], truth[quiet]),
        "quiet_top": float(np.mean([precision_at(s[q], t[q]) for s, t, q in zip(rank, truth, quiet)])),
    }


def run(month: str) -> dict:
    train_end, calibrate_start, calibrate_end, end = periods(month)
    grid = load(train_end)
    skip = incomplete()
    x, y = sample(grid, rows(grid, grid.start, train_end, skip), ROWS_FOR_TRAINING)
    x_calibrate, y_calibrate = sample(grid, rows(grid, calibrate_start, calibrate_end, skip), 2_000_000)
    days = rows(grid, calibrate_end + timedelta(days=1), end, skip)
    truth = np.stack([grid.active[d + 1] for d in days])
    quiet = np.stack([grid.window("active", d, 7) == 0 for d in days])
    inputs = np.concatenate([features(grid, d) for d in days])
    result = {
        "month": month, "days": len(days), "hexagons": len(grid.cells), "examples": len(y),
        "active_share": float(truth.mean()), "quiet_active_share": float(truth[quiet].mean()), "models": {},
    }  # fmt: skip
    for name, n in REFERENCES.items():
        score = np.stack([grid.window("active", d, n) / n for d in days])
        result["models"][name] = measure(score, score, truth, quiet)
    for name, model in candidates().items():
        began = time.perf_counter()
        model.fit(x, y)
        seconds = time.perf_counter() - began
        calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(model.predict_proba(x_calibrate)[:, 1], y_calibrate)
        rank = model.predict_proba(inputs)[:, 1]
        result["models"][name] = {
            **measure(rank.reshape(truth.shape), calibrator.predict(rank).reshape(truth.shape), truth, quiet),
            "seconds": seconds,
        }
        print(month, name, {k: round(v, 4) for k, v in result["models"][name].items()}, flush=True)
    return result


def gain(models: dict, name: str, metric: str = "pr_auc") -> float:
    return models[name][metric] / max(models[reference][metric] for reference in REFERENCES) - 1


def summary() -> str:
    found = [json.loads((DATA / f"compare_{month}.json").read_text()) for month in MONTHS]
    lines = ["| Method | " + " | ".join(MONTHS) + " | Average | Gain over the best reference | Quiet hexagons |", "|---|" + "---:|" * (len(MONTHS) + 3)]
    for name in found[0]["models"]:
        scores = [month["models"][name]["pr_auc"] for month in found]
        gains = "" if name in REFERENCES else f"{min(gain(m['models'], name) for m in found):.1%} to {max(gain(m['models'], name) for m in found):.1%}"
        still = np.mean([month["models"][name]["quiet_pr_auc"] for month in found])
        lines.append(f"| {name} | " + " | ".join(f"{s:.3f}" for s in scores) + f" | {np.mean(scores):.3f} | {gains} | {still:.3f} |")
    return "\n".join(lines)


def find_openmp() -> None:
    """No macOS, o LightGBM não traz a libomp. O scikit-learn traz: recomeça o processo apontando para ela."""
    name, once = "DYLD_FALLBACK_LIBRARY_PATH", "FOGO_OPENMP"
    if sys.platform != "darwin" or once in os.environ:
        return
    folders = [str(Path(sklearn.__file__).parent / ".dylibs"), os.environ.get(name, "")]
    path = ":".join(folder for folder in folders if folder)
    os.execve(sys.executable, [sys.executable, *sys.argv], {**os.environ, name: path, once: "1"})


def main() -> None:
    if len(sys.argv) > 1:
        month = sys.argv[1]
        if month not in MONTHS:
            raise SystemExit(f"meses: {', '.join(MONTHS)}")
        find_openmp()
        (DATA / f"compare_{month}.json").write_text(json.dumps(run(month), indent=1))
    else:
        print(summary())


if __name__ == "__main__":
    main()
