import json
from pathlib import Path

import pytest

from app.brazil import BrazilMask
from app.normalize import frp_band, normalize

FIXTURE = Path(__file__).parent / "fixtures" / "censipam_sample.json"


@pytest.fixture(scope="module")
def mask() -> BrazilMask:
    return BrazilMask.load()


def test_mask_recognizes_brazilian_coordinates(mask: BrazilMask) -> None:
    assert mask.locate(-46.63, -23.55) == "SP"  # São Paulo
    assert mask.locate(-60.02, -3.12) == "AM"  # Manaus


def test_mask_rejects_neighbours(mask: BrazilMask) -> None:
    assert mask.locate(-58.38, -34.60) is None  # Buenos Aires
    assert mask.locate(-55.90, -27.36) is None  # Encarnación, Paraguai


def test_normalize_keeps_only_brazil_and_drops_broken(mask: BrazilMask) -> None:
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
    spots, total = normalize(raw, mask)

    assert total == len(raw)
    assert spots, "a fixture tem pontos válidos no Brasil"
    assert all(mask.locate(spot.lon, spot.lat) for spot in spots)
    assert len(spots) < total, "pontos inválidos e fora do Brasil devem sair"
    assert all(spot.state for spot in spots)
    assert spots == sorted(spots, key=lambda spot: spot.acquiredAt)


def test_normalize_on_empty_payload(mask: BrazilMask) -> None:
    spots, total = normalize([], mask)
    assert spots == [] and total == 0


@pytest.mark.parametrize(
    ("frp", "expected"),
    [(0, 0), (4.9, 0), (5, 1), (14.9, 1), (15, 2), (49.9, 2), (50, 3), (150, 4), (608, 4)],
)
def test_frp_band(frp: float, expected: int) -> None:
    assert frp_band(frp) == expected
