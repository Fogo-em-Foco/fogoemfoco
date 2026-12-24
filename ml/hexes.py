"""As mesmas detecções em hexágonos H3, e as entradas do modelo da segunda fase da V4.

    uv run python hexes.py    # lê ml/data/raw e grava hexes.npz

Resolução 4: 1.770 km² em média, de uns 900 a 2.100, sem encolher em direção aos polos. Os quadrados
de 0,5 grau da primeira fase vão de 3.090 km² no equador a quase zero nos polos.
"""
from __future__ import annotations

import gzip
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import date, timedelta

import h3.api.basic_int as h3
import numpy as np

from history import DATA, START, HistoryError, Window, count_cells, windows

RESOLUTION = 4
CAP = 60  # "faz 60 dias ou mais"
RINGS = 2

FEATURES = [
    "active_1", "active_3", "active_7", "active_14", "active_30",
    "count_1", "count_7", "count_30", "frp_1", "frp_7",
    "near_1", "near_3", "near_7", "around_7", "days_since",
    "latitude", "longitude", "season_sin", "season_cos", "season_sin_lat", "season_cos_lat",
]  # fmt: skip


def hex_of(latitude: float, longitude: float) -> int:
    return h3.latlng_to_cell(latitude, longitude, RESOLUTION)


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


@dataclass
class Hexes:
    """Tudo por [dia, hexágono], só nos hexágonos estudados."""

    start: date
    cells: np.ndarray
    latitude: np.ndarray
    longitude: np.ndarray
    active: np.ndarray
    sums: dict[str, np.ndarray]  # somas acumuladas: a janela [d-n+1, d] é soma[d+1] - soma[d-n+1]
    frp: np.ndarray
    since: np.ndarray

    def index(self, day: date) -> int:
        return (day - self.start).days

    def window(self, name: str, d: int, n: int) -> np.ndarray:
        return self.sums[name][d + 1] - self.sums[name][max(d + 1 - n, 0)]


def neighbours(cells: np.ndarray, universe: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Posição em ``universe`` dos vizinhos de cada hexágono: anel 1, e anéis 1 e 2 juntos.

    Vizinho que nunca teve detecção, ou que não existe (pentágonos), aponta para depois do fim.
    """
    position = {int(cell): index for index, cell in enumerate(universe)}
    empty = len(universe)
    near = np.full((len(cells), 6), empty)
    around = np.full((len(cells), 18), empty)
    for row, cell in enumerate(cells.tolist()):
        for table, rings in ((near, 1), (around, RINGS)):
            others = [position.get(other, empty) for other in h3.grid_disk(cell, rings) if other != cell]
            table[row, : len(others)] = others
    return near, around


def build(start: date, days: int, day: np.ndarray, cell: np.ndarray, count: np.ndarray, frp: np.ndarray, known_until: date) -> Hexes:
    """``known_until``: só entram hexágonos com detecção até esse dia, para a escolha não usar o futuro."""
    universe, where = np.unique(cell, return_inverse=True)
    studied = np.unique(where[day <= (known_until - start).days])
    cells = universe[studied]
    full = np.zeros((days, len(universe) + 1), np.uint8)  # a última coluna, sempre zero, é o vizinho ausente
    full[day, where] = 1
    active = full[:, studied]
    near_of, around_of = neighbours(cells, universe)
    near, around = (np.empty((days, len(cells)), np.uint8) for _ in range(2))
    for d in range(days):
        near[d] = full[d][near_of].sum(axis=1)
        around[d] = full[d][around_of].sum(axis=1)

    position = np.full(len(universe), -1)
    position[studied] = np.arange(len(studied))
    inside = position[where] >= 0
    counts, power = (np.zeros((days, len(cells)), np.float32) for _ in range(2))
    counts[day[inside], position[where[inside]]] = np.log1p(count[inside])
    power[day[inside], position[where[inside]]] = np.log1p(frp[inside])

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
    centre = np.array([h3.cell_to_latlng(int(c)) for c in cells], dtype=np.float64).reshape(-1, 2)
    return Hexes(start, cells, centre[:, 0], centre[:, 1], active, sums, power, since)


def load(known_until: date) -> Hexes:
    saved = dict(np.load(DATA / "hexes.npz"))
    days = int(saved["day"].max()) + 1
    columns = (saved[name] for name in ("day", "cell", "count", "frp_max"))
    return build(date.fromisoformat(str(saved["start"])), days, *columns, known_until)


def features(grid: Hexes, d: int) -> np.ndarray:
    """[hexágono, entrada] no fim do dia ``d``. Nada aqui pode olhar para depois de ``d``."""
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
        grid.latitude,
        grid.longitude,
        np.sin(angle) * ones,
        np.cos(angle) * ones,
        np.sin(angle) * grid.latitude,
        np.cos(angle) * grid.latitude,
    ]
    return np.stack(columns, axis=1).astype(np.float32)


if __name__ == "__main__":
    aggregate()
