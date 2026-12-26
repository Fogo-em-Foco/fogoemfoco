"""O modelo de previsão já treinado: árvores do LightGBM avaliadas só com numpy.

O arquivo vem de ``ml/freeze.py``. A conta dá o mesmo resultado do LightGBM, sem levar a biblioteca,
nem a libgomp de que ela precisa, para o servidor.
"""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date
from pathlib import Path

import numpy as np

from .forecast_inputs import NAMES

MODEL_PATH = Path(__file__).resolve().parent.parent / "data" / "forecast-model.npz"
# Quantos dias depois do último dia completo: 1 é hoje, e 2, 3 e 4 são os próximos dias (DEC-045).
LEADS = (1, 2, 3, 4)


def path_for(lead: int) -> Path:
    return MODEL_PATH if lead == 1 else MODEL_PATH.with_name(f"forecast-model-{lead}.npz")


@dataclass(frozen=True)
class Trees:
    """[árvore, nó]. Numa folha, ``left`` e ``right`` apontam para o próprio nó."""

    feature: np.ndarray
    threshold: np.ndarray
    left: np.ndarray
    right: np.ndarray
    value: np.ndarray

    def score(self, inputs: np.ndarray) -> np.ndarray:
        """Nota de cada linha, entre 0 e 1. As entradas não podem ter valor faltando."""
        if not np.isfinite(inputs).all():
            raise ValueError("entrada sem valor")
        values, rows = inputs.astype(np.float64), np.arange(len(inputs))
        total = np.zeros(len(inputs))
        for feature, threshold, left, right, value in zip(self.feature, self.threshold, self.left, self.right, self.value):
            node = np.zeros(len(inputs), np.intp)
            while True:
                below = values[rows, feature[node]] <= threshold[node]
                following = np.where(below, left[node], right[node]).astype(np.intp)
                if np.array_equal(following, node):
                    break
                node = following
            total += value[node]
        return 1 / (1 + np.exp(-total))


@dataclass(frozen=True)
class Model:
    version: str
    trees: Trees
    score_points: np.ndarray  # calibração: nota das árvores e a probabilidade que lhe corresponde
    probability_points: np.ndarray
    cells: np.ndarray  # os hexágonos previstos, em ordem
    first_day: date  # o primeiro dia de detecções conhecido
    last_day: date  # o último dia usado no treino e na calibração
    active_days: np.ndarray  # dias com detecção em cada hexágono, de first_day a last_day

    def probability(self, inputs: np.ndarray) -> np.ndarray:
        return np.interp(self.trees.score(inputs), self.score_points, self.probability_points)


def save(model: Model, path: Path) -> None:
    np.savez_compressed(
        path,
        names=np.array(NAMES),
        version=np.array(model.version),
        first_day=np.array(model.first_day.isoformat()),
        last_day=np.array(model.last_day.isoformat()),
        **{name: getattr(model, name) for name in ("score_points", "probability_points", "cells", "active_days")},
        **{field.name: getattr(model.trees, field.name) for field in fields(Trees)},
    )


def load_model(path: Path = MODEL_PATH) -> Model:
    with np.load(path) as saved:
        if saved["names"].tolist() != NAMES:
            raise ValueError("o modelo foi treinado com outras entradas")
        return Model(
            version=str(saved["version"]),
            trees=Trees(**{field.name: saved[field.name] for field in fields(Trees)}),
            first_day=date.fromisoformat(str(saved["first_day"])),
            last_day=date.fromisoformat(str(saved["last_day"])),
            **{name: saved[name] for name in ("score_points", "probability_points", "cells", "active_days")},
        )
