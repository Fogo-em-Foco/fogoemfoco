"""Entradas novas, uma de cada vez, sobre o modelo com clima de ``climate.py``.

    uv run python inputs.py 2026-02    # um mês; também 2026-05, 2026-08 e 2026-11
    uv run python inputs.py            # junta os meses já calculados e aplica a regra

Primeiro, a previsão de nuvens; depois, um uso melhor dos dados que já existiam. Cada mês usa três
sorteios das linhas de treino, porque um só varia demais para diferenças de 0,3%.
"""
from __future__ import annotations

import json
import sys

import numpy as np

from climate import WEATHER, Weather, load_weather, trial
from compare import MONTHS, REFERENCES, find_openmp, gain, periods
from hexes import FEATURES, Hexes, features, load
from history import DATA

HISTORY = ["often_60", "often_always", "dry_air_next", "temperature_7", "humidity_7"]
CLOUDS = ["cloud_next", "cloud_next_max", "cloud_next_min", "cloud_today", "cloud_7"]
NAMES = [*FEATURES, *WEATHER, *CLOUDS, *HISTORY]
SEEDS = (1, 2, 3)
# Limites fixados antes dos resultados das nuvens; as três sementes, depois (DEC-040).
MIN_CHANGE = 0.003
MIN_MONTHS = 3
STEPS = [("weather", "clouds"), ("clouds", "history")]


def dry_air(temperature: np.ndarray, humidity: np.ndarray) -> np.ndarray:
    """Déficit de pressão de vapor (kPa): quanta água o ar ainda aceita. Fórmula de Tetens."""
    return 0.6108 * np.exp(17.27 * temperature / (temperature + 237.3)) * (1 - humidity / 100)


def history(grid: Hexes, weather: Weather, d: int) -> np.ndarray:
    """Nada depois de ``d``, a não ser a previsão já emitida para d+1, que está na linha ``d`` do clima."""
    temperature, humidity = weather.values["temperature"], weather.values["humidity"]
    return np.stack(
        [
            grid.window("active", d, 60) / min(60, d + 1),
            grid.window("active", d, d + 1) / (d + 1),
            dry_air(temperature[d], humidity[d]),
            temperature[max(d - 7, 0) : d].mean(axis=0),
            humidity[max(d - 7, 0) : d].mean(axis=0),
        ],
        axis=1,
    ).astype(np.float32)


def clouds(weather: Weather, d: int) -> np.ndarray:
    """Céu previsto para d+1, e o que se previa, na véspera, para hoje e para a última semana."""
    mean = weather.values["cloud_mean"]
    tomorrow = [mean[d], weather.values["cloud_max"][d], weather.values["cloud_min"][d]]
    return np.stack([*tomorrow, mean[d - 1], mean[max(d - 7, 0) : d].mean(axis=0)], axis=1).astype(np.float32)


def run(month: str) -> dict:
    grid = load(periods(month)[0])
    weather = load_weather(grid.cells, grid.start)
    before = len(FEATURES) + len(WEATHER)
    return trial(
        month,
        grid,
        lambda d: np.concatenate([features(grid, d), weather.features(d), clouds(weather, d), history(grid, weather, d)], axis=1),
        NAMES,
        {"weather": before, "clouds": before + len(CLOUDS), "history": len(NAMES)},
        SEEDS,
    )


def verdict(found: list[dict], old: str, new: str) -> dict[str, bool]:
    pairs = [(month["models"][old], month["models"][new]) for month in found]
    change = [b["pr_auc"] / a["pr_auc"] - 1 for a, b in pairs]
    quiet = [b["quiet_pr_auc"] / a["quiet_pr_auc"] - 1 for a, b in pairs]
    better = sum(c > 0 for c in change)
    return {
        f"average change of at least {MIN_CHANGE:.1%} ({np.mean(change):+.2%})": bool(np.mean(change) >= MIN_CHANGE),
        f"better in at least {MIN_MONTHS} of {len(found)} months ({better})": better >= MIN_MONTHS,
        f"quiet hexagons not worse ({np.mean(quiet):+.1%})": bool(np.mean(quiet) >= 0),
    }


def summary() -> str:
    found = [json.loads((DATA / f"inputs_{month}.json").read_text()) for month in MONTHS]
    names = ["weather", "clouds", "history"]
    lines = []
    for title, cell in (
        ("PR-AUC", lambda models, name: f"{models[name]['pr_auc']:.3f}"),
        ("Gain over the best reference", lambda models, name: f"{gain(models, name):.1%}"),
        ("Quiet hexagons, PR-AUC", lambda models, name: f"{models[name]['quiet_pr_auc']:.3f}"),
        ("Quiet hexagons, hits in the 500 best", lambda models, name: f"{models[name]['quiet_top']:.1%}"),
        ("Hits in the 500 best", lambda models, name: f"{models[name]['top']:.1%}"),
        ("Calibration error", lambda models, name: f"{models[name]['calibration_error']:.3f}"),
    ):
        lines += [f"| {title} | " + " | ".join(MONTHS) + " |", "|---|" + "---:|" * len(MONTHS)]
        lines += [f"| {name} | " + " | ".join(cell(month["models"], name) for month in found) + " |" for name in names] + [""]
    best = [max(month["models"][name]["pr_auc"] for name in REFERENCES) for month in found]
    lines.append("best reference: " + ", ".join(f"{score:.3f}" for score in best))
    for old, new in STEPS:
        days = [b > a for month in found for a, b in zip(month["daily"][old], month["daily"][new])]
        lines += ["", f"{new}, over {old}; better on {sum(days)} of {len(days)} days"]
        lines += [f"- {text}: {'yes' if passed else 'no'}" for text, passed in verdict(found, old, new).items()]
    return "\n".join(lines)


def main() -> None:
    if len(sys.argv) == 1:
        print(summary())
        return
    month = sys.argv[1]
    if month not in MONTHS:
        raise SystemExit(f"meses: {', '.join(MONTHS)}")
    find_openmp()
    (DATA / f"inputs_{month}.json").write_text(json.dumps(run(month), indent=1))


if __name__ == "__main__":
    main()
