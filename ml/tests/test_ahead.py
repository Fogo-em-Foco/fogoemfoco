"""A previsão de mais dias: o alvo certo, e nada do futuro no modelo que pode ir para o site."""

from datetime import timedelta

import numpy as np
import pytest

from ahead import days_for, swapped
from test_inputs import START, make
from app.forecast_inputs import NAMES, TARGET, inputs  # isort: skip


@pytest.mark.parametrize("lead", [1, 2, 4])
def test_the_target_stays_inside_the_period(lead: int) -> None:
    grid, _ = make()
    first, last = START + timedelta(days=100), START + timedelta(days=130)
    days = days_for(grid, first, last, frozenset({START + timedelta(days=110)}), lead)
    assert [d + lead for d in days] == [t for t in range(100, 131) if t != 110]
    # No fim dos dados, o alvo ainda precisa existir.
    late = days_for(grid, first, START + timedelta(days=9999), frozenset(), lead)
    assert late[-1] + lead == len(grid.active) - 1


def test_only_the_weather_of_the_target_day_is_swapped() -> None:
    grid, weather = make()
    known, top, target = inputs(grid, weather, 100), swapped(grid, weather, 100, weather, 102), inputs(grid, weather, 102)
    changed = [NAMES.index(name) for name in TARGET]
    assert np.allclose(top[:, changed], target[:, changed])
    others = [i for i in range(len(NAMES)) if i not in changed]
    assert np.array_equal(top[:, others], known[:, others])
    assert np.array_equal(swapped(grid, weather, 100, weather, 100), known)


def test_the_issued_weather_does_not_look_past_the_day() -> None:
    (grid, weather), (changed, changed_weather) = make(), make(until=100)
    _, issued = make(seed=2)
    _, issued_changed = make(seed=2, until=100)
    assert np.array_equal(swapped(grid, weather, 100, issued, 100), swapped(changed, changed_weather, 100, issued_changed, 100))
