"""Treina o modelo escolhido uma última vez e grava o arquivo que o servidor usa.

    uv run python freeze.py    # recusa rodar de novo se o arquivo já existe

O método é o dos meses de ajuste: treina, e calibra nos 30 dias seguintes, que as árvores não viram.
Nada depois de 2026-12-20: a partir de 2026-12-21 são os dias do teste final (DEC-041).
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
from sklearn.isotonic import IsotonicRegression

from climate import CHOSEN, load_weather, sample
from compare import ROWS_FOR_TRAINING, THREADS, find_openmp, rows
from hexes import load
from model import incomplete, pr_auc
from app.forecast_inputs import NAMES, inputs  # isort: skip
from app.forecast_model import MODEL_PATH, Model, Trees, load_model, save  # isort: skip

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


def main() -> None:
    from lightgbm import LGBMClassifier

    grid = load(TRAIN_END)
    if grid.index(LAST_DAY) != len(grid.active) - 1:
        raise SystemExit("os dados não terminam no último dia permitido")
    weather, skip = load_weather(grid.cells, grid.start), incomplete()

    def columns(d: int) -> np.ndarray:
        return inputs(grid, weather, d)

    x, y = sample(grid, columns, rows(grid, grid.start, TRAIN_END, skip), ROWS_FOR_TRAINING, SEED)
    model = LGBMClassifier(**CHOSEN, random_state=SEED, n_jobs=THREADS, deterministic=True, force_col_wise=True, verbose=-1).fit(x, y)
    del x, y
    days = rows(grid, TRAIN_END + timedelta(days=1), LAST_DAY, skip)
    x, y = sample(grid, columns, days, 2_000_000, SEED)
    raw = model.predict_proba(x)[:, 1]
    calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(raw, y)
    frozen = Model(
        version=VERSION,
        trees=flatten(model.booster_.dump_model()),
        score_points=calibrator.X_thresholds_.astype(np.float64),
        probability_points=calibrator.y_thresholds_.astype(np.float64),
        cells=grid.cells,
        first_day=grid.start,
        last_day=LAST_DAY,
        active_days=grid.active.sum(axis=0, dtype=np.uint16),
    )
    save(frozen, MODEL_PATH)
    again = load_model()
    print(f"{len(grid.cells)} hexágonos, {len(days)} dias de calibração, {MODEL_PATH.stat().st_size / 1024:.0f} KB")
    print(f"maior diferença para o LightGBM: {np.abs(again.trees.score(x) - raw).max():.1e}")
    print(f"maior diferença na probabilidade: {np.abs(again.probability(x) - calibrator.predict(raw)).max():.1e}")
    print(f"PR-AUC nos dias de calibração, que as árvores não viram (não é o teste): {pr_auc(raw, y):.3f}")


if __name__ == "__main__":
    if MODEL_PATH.exists():
        raise SystemExit("o modelo já está congelado; ele não muda antes do teste final")
    find_openmp()
    main()
