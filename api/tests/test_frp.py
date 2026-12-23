import pytest

from app.frp import frp_band


@pytest.mark.parametrize(
    ("frp", "expected"),
    [(0, 0), (4.9, 0), (5, 1), (14.9, 1), (15, 2), (49.9, 2), (50, 3), (150, 4), (608, 4)],
)
def test_frp_band(frp: float, expected: int) -> None:
    assert frp_band(frp) == expected
