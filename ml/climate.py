"""O mesmo LightGBM, com e sem a previsão do tempo, nos mesmos dias e hexágonos.

    uv run python climate.py 2026-02    # um mês; também 2026-05, 2026-08 e 2026-11
    uv run python climate.py            # junta os meses já calculados

São os meses de ajuste de ``compare.py``. A única diferença entre os modelos é o clima.
"""
from __future__ import annotations

import json
import sys
from collections.abc import Callable
from datetime import date, timedelta

import numpy as np
from sklearn.isotonic import IsotonicRegression

from compare import LIGHTGBM, MONTHS, REFERENCES, ROWS_FOR_TRAINING, THREADS, find_openmp, gain, measure, periods, rows
from hexes import FEATURES, Hexes, features, load
from history import DATA
from model import SEED, incomplete, pr_auc
from weather import CLOUDY, DAILY

WEATHER = ["temperature_next", "humidity_next", "wind_next", "rain_next", "rain_7", "rain_30", "dry_days"]
# Quando o clima conta como ajuda: fixado antes de qualquer resultado com clima (DEC-038).
MIN_CHANGE = 0.01  # PR-AUC, em média
MIN_MONTHS = 3
WET_DAY = 1.0  # mm
DRY_CAP = 60
CHOSEN = LIGHTGBM["lightgbm_31"]


class Weather:
    """[dia, hexágono]. A linha d vem da rodada do dia d e fala do dia d+1."""

    def __init__(self, start: date, values: dict[str, np.ndarray]) -> None:
        self.start, self.values = start, values
        rain = values["rain"]
        self.rain = np.zeros((len(rain) + 1, rain.shape[1]), np.float32)
        np.cumsum(rain, axis=0, dtype=np.float32, out=self.rain[1:])
        self.dry = np.empty(rain.shape, np.uint8)
        last = np.full(rain.shape[1], DRY_CAP, np.uint8)
        for d, today in enumerate(rain):
            last = np.where(today >= WET_DAY, 0, np.minimum(last + 1, DRY_CAP)).astype(np.uint8)
            self.dry[d] = last

    def features(self, d: int) -> np.ndarray:
        """No fim do dia ``d``: a previsão para d+1 e a chuva prevista, na véspera de cada um, até d.

        A linha d-1 fala do dia d; por isso o passado para nela. "Dias sem chuva" começa em 60, então
        nas primeiras semanas quer dizer "nenhuma chuva vista ainda"."""
        if d < 1:
            raise ValueError("não há previsão anterior ao primeiro dia")
        return np.stack(
            [
                *(self.values[name][d] for name in DAILY),
                self.rain[d] - self.rain[max(d - 7, 0)],
                self.rain[d] - self.rain[max(d - 30, 0)],
                self.dry[d - 1],
            ],
            axis=1,
        ).astype(np.float32)


def load_weather(cells: np.ndarray, start: date) -> Weather:
    with np.load(DATA / "weather.npz") as saved:
        if date.fromisoformat(str(saved["start"])) != start:
            raise ValueError("clima e detecções começam em dias diferentes")
        where = np.searchsorted(saved["cell"], cells)
        if not np.array_equal(saved["cell"][where], cells):
            raise ValueError("faltam hexágonos no clima; rode weather.py aggregate de novo")
        return Weather(start, {name: saved[name][:, where] for name in DAILY + CLOUDY})


Columns = Callable[[int], np.ndarray]


def sample(grid: Hexes, columns: Columns, days: list[int], limit: int, seed: int = SEED) -> tuple[np.ndarray, np.ndarray]:
    """As mesmas linhas de ``compare.sample``, com as entradas que ``columns`` devolver para cada dia."""
    rng = np.random.default_rng(seed)
    share = min(1.0, limit / (len(days) * len(grid.cells)))
    x, y = [], []
    for d in days:
        keep = rng.random(len(grid.cells)) < share
        x.append(columns(d)[keep])
        y.append(grid.active[d + 1][keep])
    return np.concatenate(x), np.concatenate(y)


def trial(month: str, grid: Hexes, columns: Columns, names: list[str], widths: dict[str, int], seeds: tuple[int, ...] = (SEED,)) -> dict:
    """O mesmo modelo nos mesmos dias, uma vez para cada quantidade de entradas em ``widths``.

    Cada semente sorteia outras linhas para o treino; os números são a média das sementes."""
    from lightgbm import LGBMClassifier

    train_end, calibrate_start, calibrate_end, end = periods(month)
    skip = incomplete()
    days = rows(grid, calibrate_end + timedelta(days=1), end, skip)
    inputs = np.concatenate([columns(d) for d in days])
    if inputs.shape[1] != len(names):
        raise ValueError("cada entrada precisa de um nome")
    truth = np.stack([grid.active[d + 1] for d in days])
    quiet = np.stack([grid.window("active", d, 7) == 0 for d in days])
    result = {"month": month, "days": len(days), "hexagons": len(grid.cells), "models": {}, "daily": {}, "seeds": {name: [] for name in widths}}
    for name, n in REFERENCES.items():
        score = np.stack([grid.window("active", d, n) / n for d in days])
        result["models"][name] = measure(score, score, truth, quiet)
    found: dict[str, list[dict]] = {name: [] for name in widths}
    for seed in seeds:
        x, y = sample(grid, columns, rows(grid, grid.start, train_end, skip), ROWS_FOR_TRAINING, seed)
        x_calibrate, y_calibrate = sample(grid, columns, rows(grid, calibrate_start, calibrate_end, skip), 2_000_000, seed)
        for name, width in widths.items():
            model = LGBMClassifier(**CHOSEN, random_state=seed, n_jobs=THREADS, deterministic=True, force_col_wise=True, verbose=-1)
            model.fit(x[:, :width], y)
            raw = model.predict_proba(x_calibrate[:, :width])[:, 1]
            calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(raw, y_calibrate)
            rank = model.predict_proba(inputs[:, :width])[:, 1]
            shaped = rank.reshape(truth.shape)
            gains = model.booster_.feature_importance("gain")
            measured = measure(shaped, calibrator.predict(rank).reshape(truth.shape), truth, quiet)
            found[name].append(
                {
                    "measured": measured,
                    "daily": [pr_auc(s, t) for s, t in zip(shaped, truth)],
                    "quiet": [pr_auc(s[q], t[q]) for s, t, q in zip(shaped, truth, quiet)],
                    "gains": gains / gains.sum(),
                }
            )
            print(month, seed, name, {k: round(v, 4) for k, v in measured.items()}, flush=True)
        del x, y, x_calibrate, y_calibrate
    for name, each in found.items():
        result["models"][name] = {key: float(np.mean([one["measured"][key] for one in each])) for key in each[0]["measured"]}
        result["seeds"][name] = [one["measured"]["pr_auc"] for one in each]
        result["daily"][name] = np.mean([one["daily"] for one in each], axis=0).tolist()
        result["daily"][f"{name}_quiet"] = np.mean([one["quiet"] for one in each], axis=0).tolist()
        result[f"importance_{name}"] = dict(zip(names, np.mean([one["gains"] for one in each], axis=0).round(4).tolist()))
    return result


def run(month: str) -> dict:
    grid = load(periods(month)[0])
    weather = load_weather(grid.cells, grid.start)
    return trial(
        month,
        grid,
        lambda d: np.concatenate([features(grid, d), weather.features(d)], axis=1),
        [*FEATURES, *WEATHER],
        {"without": len(FEATURES), "with": len(FEATURES) + len(WEATHER)},
    )


def verdict(found: list[dict]) -> dict[str, bool]:
    """Os quatro pontos da regra; o clima só entra se todos valerem."""
    pairs = [(month["models"]["without"], month["models"]["with"]) for month in found]
    change = [new["pr_auc"] / old["pr_auc"] - 1 for old, new in pairs]
    days = [b > a for month in found for a, b in zip(month["daily"]["without"], month["daily"]["with"])]
    quiet = [new["quiet_pr_auc"] - old["quiet_pr_auc"] for old, new in pairs]
    return {
        f"average change of at least {MIN_CHANGE:.0%} ({np.mean(change):+.2%})": bool(np.mean(change) >= MIN_CHANGE),
        f"better in at least {MIN_MONTHS} of {len(found)} months ({sum(c > 0 for c in change)})": sum(c > 0 for c in change) >= MIN_MONTHS,
        f"better on more than half of the days ({sum(days)} of {len(days)})": sum(days) > len(days) / 2,
        f"quiet hexagons not worse ({np.mean(quiet):+.4f})": bool(np.mean(quiet) >= 0),
    }


def summary() -> str:
    found = [json.loads((DATA / f"climate_{month}.json").read_text()) for month in MONTHS]
    lines = [
        "| Month | Best reference | Without weather | With weather | Change | Gain without | Gain with | Quiet, without | Quiet, with | Days better |",
        "|---|" + "---:|" * 9,
    ]
    for month in found:
        models = month["models"]
        best = max(models[name]["pr_auc"] for name in REFERENCES)
        old, new = models["without"], models["with"]
        better = sum(b > a for a, b in zip(month["daily"]["without"], month["daily"]["with"]))
        lines.append(
            f"| {month['month']} | {best:.3f} | {old['pr_auc']:.3f} | {new['pr_auc']:.3f} | {new['pr_auc'] / old['pr_auc'] - 1:+.1%} "
            f"| {gain(models, 'without'):.1%} | {gain(models, 'with'):.1%} | {old['quiet_pr_auc']:.3f} | {new['quiet_pr_auc']:.3f} | {better} of {month['days']} |"
        )
    return "\n".join([*lines, "", *(f"- {text}: {'yes' if passed else 'no'}" for text, passed in verdict(found).items())])


def main() -> None:
    if len(sys.argv) == 1:
        print(summary())
        return
    month = sys.argv[1]
    if month not in MONTHS:
        raise SystemExit(f"meses: {', '.join(MONTHS)}")
    find_openmp()
    (DATA / f"climate_{month}.json").write_text(json.dumps(run(month), indent=1))


if __name__ == "__main__":
    main()
