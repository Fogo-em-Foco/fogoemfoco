"""Treina o modelo escolhido uma última vez e grava o arquivo que o servidor usa.

    uv run python freeze.py      # recusa rodar de novo se o arquivo já existe
    uv run python freeze.py 2    # dois dias depois do último dia completo; também 3 e 4 (DEC-045)

O método é o dos meses de ajuste: treina, e calibra nos 30 dias seguintes, que as árvores não viram.
Nada depois de 2026-12-20: a partir de 2026-12-21 são os dias do teste final (DEC-041).
"""
from __future__ import annotations

import sys
from datetime import date, timedelta

import numpy as np
from sklearn.isotonic import IsotonicRegression

from ahead import days_for, sample, swapped
from climate import CHOSEN, load_weather
from compare import ROWS_FOR_TRAINING, THREADS, find_openmp
from hexes import load
from model import incomplete, pr_auc
from app.forecast_inputs import NAMES, inputs  # isort: skip
from app.forecast_model import LEADS, Model, Trees, load_model, path_for, save  # isort: skip

LAST_DAY = date(2026, 12, 20)
TRAIN_END = LAST_DAY - timedelta(days=30)
SEED = 1  # uma das três sementes já usadas na escolha
VERSION = "2026-12-20"


def flatten(dump: dict) -> Trees:
    """As árvores do ``dump_model`` do LightGBM em tabelas [árvore, nó]."""
    trees = []
    for info in dump["tree_info"]:
        nodes: list[tuple] = []

        def visit(node: dict) -> int:
            index = len(nodes)
            nodes.append(())
            if "leaf_value" in node:
                nodes[index] = (0, 0.0, index, index, node["leaf_value"])
            else:
                if node["decision_type"] != "<=":
                    raise ValueError("divisão inesperada")
                left, right = visit(node["left_child"]), visit(node["right_child"])
                nodes[index] = (node["split_feature"], node["threshold"], left, right, 0.0)
            return index

        visit(info["tree_structure"])
        trees.append(nodes)
    size = max(map(len, trees))
    if size > 256 or len(NAMES) > 256:
        raise ValueError("não cabe em um byte")
    columns = [np.array([[node[k] for node in nodes] + [0] * (size - len(nodes)) for nodes in trees]) for k in range(5)]
    return Trees(*(column.astype(kind) for column, kind in zip(columns, (np.uint8, np.float64, np.uint8, np.uint8, np.float64))))


def main(lead: int) -> None:
    from lightgbm import LGBMClassifier

    grid = load(TRAIN_END)
    if grid.index(LAST_DAY) != len(grid.active) - 1:
        raise SystemExit("os dados não terminam no último dia permitido")
    weather, skip = load_weather(grid.cells, grid.start), incomplete()
    issued = weather if lead == 1 else load_weather(grid.cells, grid.start, lead)

    def columns(d: int) -> np.ndarray:
        return inputs(grid, weather, d) if lead == 1 else swapped(grid, weather, d, issued, d)

    x, y = sample(grid, columns, days_for(grid, grid.start, TRAIN_END, skip, lead), lead, ROWS_FOR_TRAINING)
    model = LGBMClassifier(**CHOSEN, random_state=SEED, n_jobs=THREADS, deterministic=True, force_col_wise=True, verbose=-1).fit(x, y)
    del x, y
    days = days_for(grid, TRAIN_END + timedelta(days=1), LAST_DAY, skip, lead)
    x, y = sample(grid, columns, days, lead, 2_000_000)
    raw = model.predict_proba(x)[:, 1]
    calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(raw, y)
    frozen = Model(
        version=VERSION if lead == 1 else f"{VERSION}+{lead}",
        trees=flatten(model.booster_.dump_model()),
        score_points=calibrator.X_thresholds_.astype(np.float64),
        probability_points=calibrator.y_thresholds_.astype(np.float64),
        cells=grid.cells,
        first_day=grid.start,
        last_day=LAST_DAY,
        active_days=grid.active.sum(axis=0, dtype=np.uint16),
    )
    path = path_for(lead)
    save(frozen, path)
    again = load_model(path)
    print(f"{len(grid.cells)} hexágonos, {len(days)} dias de calibração, {path.stat().st_size / 1024:.0f} KB")
    print(f"maior diferença para o LightGBM: {np.abs(again.trees.score(x) - raw).max():.1e}")
    print(f"maior diferença na probabilidade: {np.abs(again.probability(x) - calibrator.predict(raw)).max():.1e}")
    print(f"PR-AUC nos dias de calibração, que as árvores não viram (não é o teste): {pr_auc(raw, y):.3f}")


if __name__ == "__main__":
    chosen = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    if chosen not in LEADS:
        raise SystemExit(f"dias: {LEADS}")
    if path_for(chosen).exists():
        raise SystemExit("o modelo já está congelado; ele não muda antes do teste final")
    find_openmp()
    main(chosen)
