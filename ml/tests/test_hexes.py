"""Os hexágonos e as entradas: vizinhança certa e nada do futuro."""

from datetime import date, timedelta

import h3.api.basic_int as h3
import numpy as np
import pytest

from compare import MONTHS, periods, rows
from hexes import known
from app.forecast_inputs import FEATURES, RESOLUTION, build, features, hex_of, neighbours  # isort: skip

START = date(2025, 1, 1)
CENTRE = hex_of(-10.0, -50.0)


def world(days: int = 60, seed: int = 0) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    cells = np.array(sorted(h3.grid_disk(CENTRE, 4)), np.int64)
    rng = np.random.default_rng(seed)
    day, which = np.nonzero(rng.random((days, len(cells))) < 0.3)
    return day.astype(np.int16), cells[which], rng.integers(1, 9, len(day)), rng.random(len(day)).astype(np.float32)


def make(columns: tuple[np.ndarray, ...], days: int = 60):
    return build(START, days, *columns, known(columns[0], columns[1], 40))


def test_the_date_line_and_the_poles_have_a_hexagon() -> None:
    assert hex_of(0.0, 180.0) == hex_of(0.0, -180.0)
    assert h3.get_resolution(hex_of(90.0, 0.0)) == RESOLUTION == 4


def test_neighbours_match_h3_even_around_a_pentagon() -> None:
    pentagon = h3.get_pentagons(RESOLUTION)[0]
    for cell, expected in ((CENTRE, 6), (pentagon, 5)):
        universe = np.array(sorted(h3.grid_disk(cell, 2)), np.int64)
        near, around = neighbours(np.array([cell]), universe)
        found = {int(universe[i]) for i in near[0] if i < len(universe)}
        assert found == set(h3.grid_disk(cell, 1)) - {cell} and len(found) == expected
        assert {int(universe[i]) for i in around[0] if i < len(universe)} == set(universe.tolist()) - {cell}


def test_features_match_a_direct_count() -> None:
    day, cell, count, power = columns = world()
    grid = make(columns)
    d, row = 45, int(np.flatnonzero(grid.cells == CENTRE)[0])
    values = dict(zip(FEATURES, features(grid, d)[row]))
    ring = set(h3.grid_disk(CENTRE, 1)) - {CENTRE}
    wide = set(h3.grid_disk(CENTRE, 2)) - {CENTRE}

    def pairs(where: set[int], n: int) -> int:
        return sum(1 for a, c in zip(day.tolist(), cell.tolist()) if d - n < a <= d and c in where)

    for n in (1, 3, 7, 14, 30):
        assert values[f"active_{n}"] == pairs({CENTRE}, n)
    for n in (1, 3, 7):
        assert values[f"near_{n}"] == pairs(ring, n)
    assert values["around_7"] == pairs(wide, 7)
    mine = (cell == CENTRE) & (day <= d)
    assert values["days_since"] == d - day[mine].max()
    assert values["count_7"] == pytest.approx(np.log1p(count[mine & (day > d - 7)]).sum(), abs=1e-4)
    assert values["frp_7"] == pytest.approx(np.log1p(power[mine & (day > d - 7)]).max(), abs=1e-5)
    assert (values["latitude"], values["longitude"]) == pytest.approx(h3.cell_to_latlng(CENTRE), abs=1e-4)


def test_the_future_never_changes_the_inputs() -> None:
    day, cell, count, power = world()
    d = 45
    before = make((day, cell, count, power))
    past = day <= d
    other = world(seed=9)
    late = other[0] > d
    mixed = tuple(np.concatenate([a[past], b[late]]) for a, b in zip((day, cell, count, power), other))
    order = np.lexsort((mixed[1], mixed[0]))
    after = make(tuple(column[order] for column in mixed))
    assert np.array_equal(before.cells, after.cells)
    assert np.array_equal(features(before, d), features(after, d))
    assert not np.array_equal(before.active[d + 1], after.active[d + 1])


def test_months_are_predicted_only_from_what_came_before() -> None:
    assert periods("2026-02") == (date(2025, 12, 31), date(2026, 1, 1), date(2026, 1, 31), date(2026, 2, 28))
    grid = make(world())
    for month in MONTHS:
        train_end, start, stop, end = periods(month)
        assert train_end < start <= stop < end and end <= date(2026, 12, 20)
    skip = frozenset({START + timedelta(days=50)})
    answers = [d + 1 for d in rows(grid, START + timedelta(days=48), START + timedelta(days=52), skip)]
    assert answers == [48, 49, 51, 52]


def test_a_hexagon_first_seen_after_training_is_not_studied_but_counts_as_a_neighbour() -> None:
    day, cell, count, power = world()
    ring, d = set(h3.grid_disk(CENTRE, 1)) - {CENTRE}, 45
    late = max(ring)
    keep = (cell != late) | (day > 40)  # o treino vai até o dia 40
    grid = make((day[keep], cell[keep], count[keep], power[keep]))
    assert late in cell[keep] and late not in grid.cells
    row = int(np.flatnonzero(grid.cells == CENTRE)[0])
    pairs = [(a, c) for a, c in zip(day[keep].tolist(), cell[keep].tolist()) if d - 7 < a <= d and c in ring]
    assert any(c == late for _, c in pairs)
    assert dict(zip(FEATURES, features(grid, d)[row]))["near_7"] == len(pairs)
