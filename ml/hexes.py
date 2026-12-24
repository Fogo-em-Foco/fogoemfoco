"""As mesmas detecções em hexágonos H3, e as entradas do modelo da segunda fase da V4.

    uv run python hexes.py    # lê ml/data/raw e grava hexes.npz

Resolução 4: 1.770 km² em média, de uns 900 a 2.100, sem encolher em direção aos polos. Os quadrados
de 0,5 grau da primeira fase vão de 3.090 km² no equador a quase zero nos polos.
"""
from __future__ import annotations

import gzip
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np

from history import DATA, START, HistoryError, Window, count_cells, windows

# As contas ficam no servidor, para o treino e o uso diário serem iguais.
sys.path.append(str(Path(__file__).resolve().parents[1] / "api"))
from app.forecast_inputs import Hexes, build, hex_of  # noqa: E402


def _count(window: Window) -> tuple[dict[tuple[date, int], tuple[int, float]], int]:
    return count_cells(gzip.decompress(window.path.read_bytes()).decode(), window, hex_of)


def aggregate() -> None:
    """Soma os dois satélites por hexágono e dia UTC."""
    todo = windows()
    if any(not window.path.exists() for window in todo):
        raise HistoryError("faltam janelas; rode history.py download antes")
    cells: dict[tuple[date, int], tuple[int, float]] = {}
    invalid = 0
    with ProcessPoolExecutor(max_workers=6) as pool:
        for found, bad in pool.map(_count, todo):
            invalid += bad
            for key, (count, highest) in found.items():
                before, power = cells.get(key, (0, 0.0))
                cells[key] = (before + count, max(power, highest))
    keys = sorted(cells)
    np.savez_compressed(
        DATA / "hexes.npz",
        start=np.array(START.isoformat()),
        day=np.array([(day - START).days for day, _ in keys], dtype=np.int16),
        cell=np.array([cell for _, cell in keys], dtype=np.int64),
        count=np.array([cells[key][0] for key in keys], dtype=np.int32),
        frp_max=np.array([cells[key][1] for key in keys], dtype=np.float32),
    )
    print(f"{sum(c for c, _ in cells.values())} detecções, {len(keys)} pares dia-hexágono, {invalid} linhas inválidas")
    print(f"{len({cell for _, cell in keys})} hexágonos diferentes")


def known(day: np.ndarray, cell: np.ndarray, last: int) -> np.ndarray:
    """Só entram hexágonos com detecção até o dia ``last``, para a escolha não usar o futuro."""
    return np.unique(cell[day <= last])


def load(known_until: date) -> Hexes:
    saved = dict(np.load(DATA / "hexes.npz"))
    days = int(saved["day"].max()) + 1
    start = date.fromisoformat(str(saved["start"]))
    cells = known(saved["day"], saved["cell"], (known_until - start).days)
    return build(start, days, saved["day"], saved["cell"], saved["count"], saved["frp_max"], cells)


if __name__ == "__main__":
    aggregate()
