"""Estima em quais quadrados de 0,5 grau haverá detecção no dia seguinte (issue #29, etapa 2).

    uv run python model.py train   # treino e ajuste; não olha para o período de teste
    uv run python model.py test    # avaliação final, feita uma vez só

Entradas do dia D: só detecções de até o fim de D. Resposta: houve detecção em D+1?
Ressalva: os arquivos já trazem o que chegou atrasado à NASA; no uso real, o último dia
teria um pouco menos de dados.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import pickle
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from history import CELL_DEGREES, COLUMNS, DATA, ROWS

# As datas são as do dia previsto (D+1). Fixadas antes de qualquer resultado (DEC-037).
TRAIN_END = date(2026, 7, 31)
CHOOSE_END = date(2026, 8, 31)  # agosto escolhe os parâmetros
CALIBRATE_END = date(2026, 9, 30)  # setembro ajusta as probabilidades
WARM_UP = 30  # dias de passado que as entradas precisam
CAP = 60  # "faz 60 dias ou mais"
TOP = 500
ROWS_FOR_TRAINING = 5_000_000
SEED = 29

# Critério para continuar, fixado antes do teste (DEC-037).
MIN_GAIN = 0.10  # PR-AUC acima da melhor referência
MAX_CALIBRATION_ERROR = 0.02
TOTAL_RATIO = (0.9, 1.1)  # quadrados previstos / observados

FEATURES = [
    "active_1", "active_3", "active_7", "active_14", "active_30",
    "count_1", "count_7", "count_30", "frp_1", "frp_7",
    "near_1", "near_3", "near_7", "around_7", "days_since",
    "latitude", "longitude", "season_sin", "season_cos", "season_sin_lat", "season_cos_lat",
]  # fmt: skip
REFERENCES = ["yesterday", "last_7_days", "last_30_days"]


@dataclass
class Grid:
    """Tudo por [dia, quadrado], só nos quadrados estudados."""

    start: date
    cells: np.ndarray
    active: np.ndarray
    sums: dict[str, np.ndarray]  # somas acumuladas: a janela [d-n+1, d] é soma[d+1] - soma[d-n+1]
    frp: np.ndarray
    since: np.ndarray

    @property
    def days(self) -> int:
        return len(self.active)

    def index(self, day: date) -> int:
        return (day - self.start).days

    def window(self, name: str, d: int, n: int) -> np.ndarray:
        return self.sums[name][d + 1] - self.sums[name][max(d + 1 - n, 0)]


def _box_sum(grid: np.ndarray, radius: int) -> np.ndarray:
    """Soma dos vizinhos, sem o próprio quadrado. A longitude dá a volta; os polos não."""
    wide = sum(np.roll(grid, shift, axis=2) for shift in range(-radius, radius + 1))
    padded = np.pad(wide, ((0, 0), (radius, radius), (0, 0)))
    return sum(padded[:, r : r + ROWS] for r in range(2 * radius + 1)) - grid


def build(start: date, days: int, day: np.ndarray, cell: np.ndarray, count: np.ndarray, frp: np.ndarray) -> Grid:
    # Só entram quadrados com alguma detecção no treino: os outros não podem depender do futuro.
    known = day <= (TRAIN_END - start).days
    cells = np.unique(cell[known])
    full = np.zeros((days, ROWS * COLUMNS), np.uint8)
    full[day, cell] = 1
    active = full[:, cells]
    near, around = (np.empty((days, len(cells)), np.uint8) for _ in range(2))
    for first in range(0, days, 60):
        block = full[first : first + 60].reshape(-1, ROWS, COLUMNS)
        near[first : first + 60] = _box_sum(block, 1).reshape(len(block), -1)[:, cells]
        around[first : first + 60] = _box_sum(block, 2).reshape(len(block), -1)[:, cells]

    position = np.full(ROWS * COLUMNS, -1)
    position[cells] = np.arange(len(cells))
    inside = position[cell] >= 0
    counts, power = (np.zeros((days, len(cells)), np.float32) for _ in range(2))
    counts[day[inside], position[cell[inside]]] = np.log1p(count[inside])
    power[day[inside], position[cell[inside]]] = np.log1p(frp[inside])

    since = np.empty((days, len(cells)), np.uint8)
    last = np.full(len(cells), CAP, np.uint8)
    for d in range(days):
        last = np.where(active[d] == 1, 0, np.minimum(last + 1, CAP)).astype(np.uint8)
        since[d] = last

    def cumulative(values: np.ndarray) -> np.ndarray:
        total = np.zeros((days + 1, values.shape[1]), np.float32)
        np.cumsum(values, axis=0, dtype=np.float32, out=total[1:])
        return total

    sums = {name: cumulative(v) for name, v in {"active": active, "count": counts, "near": near, "around": around}.items()}
    return Grid(start, cells, active, sums, power, since)


def load() -> tuple[Grid, dict[str, np.ndarray]]:
    saved = dict(np.load(DATA / "cells.npz"))
    start = date.fromisoformat(str(saved["start"]))
    grid = build(start, int(saved["day"].max()) + 1, saved["day"], saved["cell"], saved["count"], saved["frp_max"])
    return grid, saved


def features(grid: Grid, d: int) -> np.ndarray:
    """[quadrado, entrada] no fim do dia ``d``. Nada aqui pode olhar para depois de ``d``."""
    latitude = (grid.cells // COLUMNS + 0.5) * CELL_DEGREES - 90
    longitude = (grid.cells % COLUMNS + 0.5) * CELL_DEGREES - 180
    angle = 2 * np.pi * (grid.start + timedelta(days=d + 1)).timetuple().tm_yday / 365.25
    ones = np.ones(len(grid.cells))
    columns = [
        *(grid.window("active", d, n) for n in (1, 3, 7, 14, 30)),
        *(grid.window("count", d, n) for n in (1, 7, 30)),
        grid.frp[d],
        grid.frp[max(d - 6, 0) : d + 1].max(axis=0),
        *(grid.window("near", d, n) for n in (1, 3, 7)),
        grid.window("around", d, 7),
        grid.since[d],
        latitude,
        longitude,
        np.sin(angle) * ones,
        np.cos(angle) * ones,
        np.sin(angle) * latitude,
        np.cos(angle) * latitude,
    ]
    return np.stack(columns, axis=1).astype(np.float32)


def references(grid: Grid, d: int) -> dict[str, np.ndarray]:
    return {name: grid.window("active", d, n) / n for name, n in zip(REFERENCES, (1, 7, 30))}


def label(grid: Grid, d: int) -> np.ndarray:
    return grid.active[d + 1]


def pr_auc(score: np.ndarray, truth: np.ndarray) -> float:
    """Área precisão-cobertura (average precision), com os empates em ordem ao acaso.

    É o valor esperado exato. O do scikit-learn avalia cada grupo empatado só no fim dele, o que
    prejudica as referências: "últimos 30 dias" tem apenas 31 valores possíveis.
    """
    order = np.argsort(-score, kind="stable")
    ranked, hits = score[order], truth[order].astype(np.float64)
    start = np.flatnonzero(np.r_[True, ranked[1:] != ranked[:-1]])
    size = np.diff(np.r_[start, len(ranked)])
    inside = np.add.reduceat(hits, start)
    before = np.cumsum(inside) - inside
    n, p, seen = (np.repeat(values, size) for values in (size, inside, before))
    place = np.arange(len(ranked)) - np.repeat(start, size)  # 0 = primeiro do grupo
    # Chance de haver acerto nesta posição x precisão esperada, se houver.
    expected = p / n * (seen + 1 + place * (p - 1) / np.maximum(n - 1, 1)) / (np.arange(len(ranked)) + 1)
    return float(expected.sum() / hits.sum())


def precision_at(score: np.ndarray, truth: np.ndarray, k: int = TOP) -> float:
    """Acerto nos ``k`` maiores. Num empate na fronteira, vale a média: a ordem não ajuda ninguém."""
    k = min(k, len(score))
    limit = np.partition(score, -k)[-k]
    above, tied = score > limit, score == limit
    return float((truth[above].sum() + truth[tied].mean() * (k - above.sum())) / k)


def calibration(score: np.ndarray, truth: np.ndarray, bins: int = 10) -> tuple[float, list[tuple[float, float, int]]]:
    """Erro médio entre probabilidade e frequência, e cada faixa: (média prevista, observada, casos)."""
    which = np.minimum((score * bins).astype(int), bins - 1)
    table = [
        (float(score[which == b].mean()), float(truth[which == b].mean()), int((which == b).sum()))
        for b in range(bins)
        if (which == b).any()
    ]
    return sum(abs(p - o) * n for p, o, n in table) / len(score), table


def rows(grid: Grid, first: date, last: date, skip: frozenset[date] = frozenset()) -> list[int]:
    """Dias D cujo dia seguinte está em [first, last]. ``skip``: dias que não servem de resposta,
    porque faltou dado de um satélite e "sem detecção" pode ser mentira."""
    span = range(max(grid.index(first) - 1, WARM_UP - 1), min(grid.index(last), grid.days - 1))
    return [d for d in span if grid.start + timedelta(days=d + 1) not in skip]


def incomplete() -> frozenset[date]:
    with (DATA / "incomplete_days.csv").open() as file:
        return frozenset(date.fromisoformat(row["day"]) for row in csv.DictReader(file))


def stack(grid: Grid, days: list[int], share: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(SEED)
    x, y = [], []
    for d in days:
        keep = rng.random(len(grid.cells)) < share
        x.append(features(grid, d)[keep])
        y.append(label(grid, d)[keep])
    return np.concatenate(x), np.concatenate(y)


CANDIDATES = [
    {"learning_rate": 0.1, "max_leaf_nodes": 31, "max_iter": 200},
    {"learning_rate": 0.1, "max_leaf_nodes": 63, "max_iter": 300},
    {"learning_rate": 0.05, "max_leaf_nodes": 127, "max_iter": 400},
]


def fingerprint(name: str) -> str:
    return hashlib.sha256((DATA / name).read_bytes()).hexdigest()


def train() -> None:
    if (DATA / "test.json").exists():
        raise SystemExit("o teste já foi usado; treinar de novo depois de ver o resultado o invalidaria")
    grid, _ = load()
    skip = incomplete()
    days = rows(grid, grid.start, TRAIN_END, skip)
    share = min(1.0, ROWS_FOR_TRAINING / (len(days) * len(grid.cells)))
    x, y = stack(grid, days, share)
    print(f"{len(grid.cells)} quadrados, {len(y)} exemplos de treino ({share:.0%}), {y.mean():.2%} com detecção", flush=True)
    august = rows(grid, TRAIN_END + timedelta(days=1), CHOOSE_END, skip)
    september = rows(grid, CHOOSE_END + timedelta(days=1), CALIBRATE_END, skip)
    x_august, y_august = stack(grid, august)

    def fitted(model) -> tuple[float, object]:
        model.fit(x, y)
        score = pr_auc(model.predict_proba(x_august)[:, 1], y_august)
        return score, model

    chosen, log = {}, {}
    chosen["logistic"] = fitted(make_pipeline(StandardScaler(), LogisticRegression(max_iter=300)))
    log["logistic"] = chosen["logistic"][0]
    print("logistic", f"{log['logistic']:.4f}", flush=True)
    for options in CANDIDATES:
        # early_stopping separaria linhas ao acaso, misturando dias: fica desligado.
        result = fitted(HistGradientBoostingClassifier(**options, early_stopping=False, random_state=SEED))
        log[f"trees {options}"] = result[0]
        print(options, f"{result[0]:.4f}", flush=True)
        if "trees" not in chosen or result[0] > chosen["trees"][0]:
            chosen["trees"] = result
    for name in REFERENCES:
        score = np.concatenate([references(grid, d)[name] for d in august])
        log[name] = pr_auc(score, y_august)
        print(name, f"{log[name]:.4f}", flush=True)

    x_september, y_september = stack(grid, september)
    saved = {}
    for name, (_, model) in chosen.items():
        raw = model.predict_proba(x_september)[:, 1]
        saved[name] = (model, IsotonicRegression(out_of_bounds="clip").fit(raw, y_september))
    (DATA / "model.pkl").write_bytes(pickle.dumps({"models": saved, "august": log, "cells": grid.cells, "examples": len(y), "source": fingerprint("cells.npz")}))


def predict(model: tuple, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(valor original, que ordena; probabilidade calibrada, que se mostra)."""
    estimator, calibrator = model
    raw = estimator.predict_proba(x)[:, 1]
    return raw, calibrator.predict(raw)


def evaluate(scores: dict[str, tuple[np.ndarray, np.ndarray]], truth: np.ndarray, quiet: np.ndarray, dates: list[date], first: date) -> dict:
    """``scores``: (ordem, probabilidade) de cada método. Tudo em [dia previsto, quadrado], na ordem de ``dates``. As semanas contam a partir de ``first``, mesmo que esse dia tenha ficado de fora.
    ``quiet``: sem detecção nos 7 dias até D."""
    week = np.array([(day - first).days // 7 for day in dates])
    # Semanas com pelo menos 5 dias válidos; a sobra do fim fica só no total.
    kept = [w for w in range(week[-1] + 1) if (week == w).sum() >= 5]
    weeks = [week == w for w in kept]
    result: dict = {
        "days": len(dates), "cells": truth.shape[1], "active_share": float(truth.mean()),
        "quiet_active_share": float(truth[quiet].mean()), "models": {},
    }  # fmt: skip
    for name, (rank, score) in scores.items():
        error, table = calibration(score.ravel(), truth.ravel())
        result["models"][name] = {
            "pr_auc": pr_auc(rank.ravel(), truth.ravel()),
            "top": float(np.mean([precision_at(s, t) for s, t in zip(rank, truth)])),
            "brier": float(np.mean((score - truth) ** 2)),
            "calibration_error": error,
            "total_ratio": float(score.sum() / truth.sum()),
            "calibration": table,
            "weeks": [pr_auc(rank[w].ravel(), truth[w].ravel()) for w in weeks],
            "quiet_pr_auc": pr_auc(rank[quiet], truth[quiet]),
            "quiet_top": float(np.mean([precision_at(s[q], t[q]) for s, t, q in zip(rank, truth, quiet)])),
        }
    result["week_starts"] = [(first + timedelta(days=7 * w)).isoformat() for w in kept]
    result["decision"] = decide(result["models"])
    return result


def decide(models: dict[str, dict]) -> dict:
    """Aplica o critério combinado. Vale o modelo de árvores contra a melhor referência no teste."""
    mine = models["trees"]
    best = max(REFERENCES, key=lambda name: models[name]["pr_auc"])
    gain = mine["pr_auc"] / models[best]["pr_auc"] - 1
    # Em cada semana, contra a melhor referência daquela semana: a comparação mais dura.
    wins = sum(m > max(models[name]["weeks"][i] for name in REFERENCES) for i, m in enumerate(mine["weeks"]))
    checks = {
        "gain": gain >= MIN_GAIN,
        "weeks": wins * 2 > len(mine["weeks"]),
        "calibration": mine["calibration_error"] <= MAX_CALIBRATION_ERROR
        and TOTAL_RATIO[0] <= mine["total_ratio"] <= TOTAL_RATIO[1],
    }
    return {"best_reference": best, "gain": gain, "weeks_won": wins, "weeks": len(mine["weeks"]), "checks": checks, "continue": all(checks.values())}


def test() -> None:
    output = DATA / "test.json"
    if output.exists():
        raise SystemExit("o teste já foi usado; repetir para escolher algo invalidaria o resultado")
    grid, saved = load()
    stored = pickle.loads((DATA / "model.pkl").read_bytes())  # arquivo local, criado por train()
    if stored["source"] != fingerprint("cells.npz") or not np.array_equal(stored["cells"], grid.cells):
        raise SystemExit("os dados mudaram depois do treino; treine de novo antes do teste")
    first = CALIBRATE_END + timedelta(days=1)
    skip = incomplete()
    days = rows(grid, first, grid.start + timedelta(days=grid.days - 1), skip)
    dates = [grid.start + timedelta(days=d + 1) for d in days]
    scores: dict[str, list] = {name: [] for name in [*REFERENCES, *stored["models"]]}
    for d in days:
        for name, score in references(grid, d).items():
            scores[name].append((score, score))
        x = features(grid, d)
        for name, model in stored["models"].items():
            scores[name].append(predict(model, x))
    stacked = {name: tuple(np.stack(side).astype(np.float64) for side in zip(*values)) for name, values in scores.items()}
    truth = np.stack([label(grid, d) for d in days])
    quiet = np.stack([grid.window("active", d, 7) == 0 for d in days])
    result = evaluate(stacked, truth, quiet, dates, first)
    result["first"], result["last"] = dates[0].isoformat(), dates[-1].isoformat()
    result["left_out"] = sorted(day.isoformat() for day in skip if day >= first)
    result["files"] = {name: fingerprint(name) for name in ("model.pkl", "cells.npz", "incomplete_days.csv")}
    tested = saved["day"] >= days[0] + 1
    result["active_outside_studied_cells"] = float(1 - np.isin(saved["cell"][tested], grid.cells).mean())
    result["august"], result["examples"] = stored["august"], stored["examples"]
    arrays = {name: probability for name, (_, probability) in stacked.items()} | {f"{name}_rank": rank for name, (rank, _) in stacked.items()}
    np.savez_compressed(DATA / "test_scores.npz", dates=np.array([day.isoformat() for day in dates]), cells=grid.cells, truth=truth, **arrays)
    output.write_text(json.dumps(result, indent=1))  # por último: é o que marca o teste como usado
    print(json.dumps({k: v for k, v in result.items() if k != "models"}, indent=1))
    for name, m in result["models"].items():
        print(f"{name:13}", *(f"{key} {m[key]:.4f}" for key in ("pr_auc", "top", "brier", "calibration_error", "total_ratio", "quiet_pr_auc", "quiet_top")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["train", "test"])
    {"train": train, "test": test}[parser.parse_args().command]()
