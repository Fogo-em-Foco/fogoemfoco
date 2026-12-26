"""Até quantos dias à frente a previsão ainda é útil?

    uv run python ahead.py 2026-02    # um mês; também 2026-05, 2026-08 e 2026-11
    uv run python ahead.py            # junta os meses já calculados

``lead`` conta a partir do último dia completo ``d``: 1 é o dia que acabou de começar (o modelo
congelado), 2 é amanhã para quem abre o site, 3 e 4 os seguintes. Tudo antes de 2026-12-21.

Três modelos por dia, com as mesmas linhas:
- ``known``: as 38 entradas de hoje. O tempo previsto só alcança d+1. É honesto e não baixa nada.
- ``issued``: o tempo do dia previsto, na rodada do próprio dia ``d``. Honesto; pede ``weather.py download 2``, 3 e 4.
- ``ceiling``: o tempo do próprio dia previsto, mas emitido na véspera dele. Usa informação que não
  existiria no dia ``d``: não serve para publicar, só mostra o máximo que baixar mais clima daria.
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta

import numpy as np
from sklearn.isotonic import IsotonicRegression

from climate import CHOSEN, load_weather
from compare import MONTHS, REFERENCES, ROWS_FOR_TRAINING, THREADS, WARM_UP, find_openmp, gain, measure, periods
from hexes import load
from history import DATA
from model import incomplete
from weather import name_of
from app.forecast_inputs import Hexes, Weather, inputs, inputs_ahead  # isort: skip

LEADS = (1, 2, 3, 4)
SEED = 1
# Escrito antes de qualquer resultado: um dia só pode ir para a tela se, nos quatro meses,
MIN_GAIN = 0.05  # o ganho médio sobre a melhor regra simples for este (o mínimo da DEC-041),
MAX_ERROR = 0.02  # a calibração for boa, e o ganho for positivo em todos os meses.


def days_for(grid: Hexes, first: date, last: date, skip: frozenset[date], lead: int) -> list[int]:
    """Dias ``d`` cujo alvo, ``d + lead``, está em [first, last] e tem os dois satélites completos."""
    span = range(max(grid.index(first) - lead, WARM_UP - 1), min(grid.index(last), len(grid.active) - 1) - lead + 1)
    return [d for d in span if grid.start + timedelta(days=d + lead) not in skip]


def swapped(grid: Hexes, weather: Weather, d: int, other: Weather, row: int) -> np.ndarray:
    """As entradas do dia ``d``, com o tempo do dia previsto tirado da linha ``row`` de ``other``."""
    return inputs_ahead(grid, weather, d, {name: values[row] for name, values in other.values.items()})


def sample(grid: Hexes, columns, days: list[int], lead: int, limit: int) -> tuple[np.ndarray, np.ndarray]:
    """Linhas sorteadas dos dias ``days`` e se houve detecção ``lead`` dias depois."""
    rng = np.random.default_rng(SEED)
    share = min(1.0, limit / (len(days) * len(grid.cells)))
    x, y = [], []
    for d in days:
        keep = rng.random(len(grid.cells)) < share
        x.append(columns(d)[keep])
        y.append(grid.active[d + lead][keep])
    return np.concatenate(x), np.concatenate(y)


def run(month: str) -> dict:
    from lightgbm import LGBMClassifier

    train_end, calibrate_start, calibrate_end, end = periods(month)
    grid = load(train_end)
    weather, skip = load_weather(grid.cells, grid.start), incomplete()
    path = DATA / f"ahead_{month}.json"
    result: dict = json.loads(path.read_text()) if path.exists() else {"month": month, "leads": {}}
    for lead in LEADS:
        days = days_for(grid, calibrate_end + timedelta(days=1), end, skip, lead)
        truth = np.stack([grid.active[d + lead] for d in days])
        quiet = np.stack([grid.window("active", d, 7) == 0 for d in days])
        models = result["leads"].get(str(lead), {}).get("models", {})
        for name, n in REFERENCES.items():
            score = np.stack([grid.window("active", d, n) / n for d in days])
            models[name] = measure(score, score, truth, quiet)
        kinds = {"known": lambda d: inputs(grid, weather, d)}
        if lead > 1:
            # A linha d + lead - 1 é a véspera do dia previsto: olha o futuro de propósito.
            kinds["ceiling"] = lambda d, lead=lead: swapped(grid, weather, d, weather, d + lead - 1)
            if (DATA / f"{name_of(lead)}.npz").exists():
                issued = load_weather(grid.cells, grid.start, lead)
                kinds["issued"] = lambda d, issued=issued: swapped(grid, weather, d, issued, d)
        for name, columns in kinds.items():
            if name in models:  # já medido: o arquivo do mês guarda o que ficou pronto
                continue
            x, y = sample(grid, columns, days_for(grid, grid.start, train_end, skip, lead), lead, ROWS_FOR_TRAINING)
            model = LGBMClassifier(**CHOSEN, random_state=SEED, n_jobs=THREADS, deterministic=True, force_col_wise=True, verbose=-1).fit(x, y)
            x, y = sample(grid, columns, days_for(grid, calibrate_start, calibrate_end, skip, lead), lead, 2_000_000)
            calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(model.predict_proba(x)[:, 1], y)
            del x, y
            rank = np.stack([model.predict_proba(columns(d))[:, 1] for d in days])
            models[name] = measure(rank, calibrator.predict(rank.ravel()).reshape(rank.shape), truth, quiet)
            print(month, lead, name, {k: round(v, 4) for k, v in models[name].items()}, f"gain {gain(models, name):.1%}", flush=True)
        result["leads"][str(lead)] = {"days": len(days), "models": models}
    return result


def summary() -> str:
    found = [json.loads((DATA / f"ahead_{month}.json").read_text()) for month in MONTHS]
    lines = ["| Lead | Model | " + " | ".join(MONTHS) + " | Average | Average gain | Lowest gain | Quiet | Worst calibration | Passes |", "|---|---|" + "---:|" * (len(MONTHS) + 5) + "---|"]
    for lead in map(str, LEADS):
        each = [month["leads"][lead]["models"] for month in found]
        for name in [name for name in ("known", "issued", "ceiling") if name in each[0]]:
            scores = [models[name]["pr_auc"] for models in each]
            gains = [gain(models, name) for models in each]
            error = max(models[name]["calibration_error"] for models in each)
            passes = np.mean(gains) >= MIN_GAIN and min(gains) > 0 and error <= MAX_ERROR
            lines.append(
                f"| {lead} | {name} | " + " | ".join(f"{s:.3f}" for s in scores) + f" | {np.mean(scores):.3f} | {np.mean(gains):.1%} | {min(gains):.1%} "
                f"| {np.mean([m[name]['quiet_pr_auc'] for m in each]):.3f} | {error:.4f} | {'yes' if passes else 'no'} |"
            )
    return "\n".join(lines)


def main() -> None:
    if len(sys.argv) == 1:
        print(summary())
        return
    month = sys.argv[1]
    if month not in MONTHS:
        raise SystemExit(f"meses: {', '.join(MONTHS)}")
    find_openmp()
    (DATA / f"ahead_{month}.json").write_text(json.dumps(run(month), indent=1))


if __name__ == "__main__":
    main()
