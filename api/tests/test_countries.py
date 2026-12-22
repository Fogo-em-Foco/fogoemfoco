from __future__ import annotations

from app.countries import locate


def test_known_places() -> None:
    places = {
        "BRA": (-56.1, -15.6),  # Cuiabá
        "USA": (-155.27, 19.41),  # Kilauea, Havaí
        "FRA": (2.35, 48.86),  # ISO_A3 é -99 no Natural Earth; ADM0_A3 não
        "NOR": (10.75, 59.91),
        "CAF": (20.5, 6.5),
        "AUS": (131.4, -29.93),
    }
    assert locate(list(places.values())) == list(places)


def test_open_sea_has_no_country() -> None:
    assert locate([(-30.0, 0.0), (-56.1, -15.6)]) == [None, "BRA"]


def test_just_off_the_simplified_coast_goes_to_the_nearest_country() -> None:
    """Ponta do Seixas, Paraíba: em terra, mas no limite da costa simplificada."""
    assert locate([(-34.79, -7.15)]) == ["BRA"]


def test_no_points() -> None:
    assert locate([]) == []
