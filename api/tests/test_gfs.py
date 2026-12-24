"""Campos do GFS usados na previsão: sem rede. O arquivo é real (rodada de 2026-12-19 18:00 UTC,
previsão de 12 h, 1 grau), e os valores esperados foram lidos dele pela biblioteca oficial, ecCodes."""
from __future__ import annotations

import json
import struct
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.gfs import CLOUDS, HUMIDITY, RAIN, TEMPERATURE, WIND_EAST, GribError, read_field

FIXTURES = Path(__file__).parent / "fixtures"
OFFICIAL = json.loads((FIXTURES / "gfs_weather_1deg_eccodes.json").read_text())
RUN = datetime(2026, 12, 19, 18, tzinfo=timezone.utc)
END = RUN + timedelta(hours=12)


def messages() -> list[bytes]:
    data, found, at = (FIXTURES / "gfs_weather_1deg.grib2").read_bytes(), [], 0
    while at < len(data):
        length = struct.unpack_from(">Q", data, at + 8)[0]
        found.append(data[at : at + length])
        at += length
    return found


MESSAGES = dict(zip(("temperature", "humidity", "rain", "clouds"), messages()))
FIELDS = {"temperature": TEMPERATURE, "humidity": HUMIDITY, "rain": RAIN, "clouds": CLOUDS}


@pytest.mark.parametrize("name", FIELDS)
def test_the_reader_agrees_with_the_official_library(name: str) -> None:
    values, run, start, end = read_field(MESSAGES[name], FIELDS[name])
    assert (run, end) == (RUN, END)
    assert start == (END - timedelta(hours=6) if name in ("rain", "clouds") else END)
    assert values.shape == (181, 360)
    assert values.mean() == pytest.approx(OFFICIAL[name]["mean"], abs=1e-5)
    for row, column, expected in OFFICIAL[name]["points"]:
        assert values[row, column] == pytest.approx(expected, abs=1e-3)


def test_another_field_is_refused() -> None:
    for name, wrong in (("temperature", HUMIDITY), ("humidity", WIND_EAST), ("rain", TEMPERATURE), ("temperature", RAIN), ("clouds", RAIN), ("rain", CLOUDS)):
        with pytest.raises(GribError):
            read_field(MESSAGES[name], wrong)


@pytest.mark.parametrize("data", [b"", b"<html>erro</html>" * 20, MESSAGES["rain"][:-1], MESSAGES["rain"] + b"x", MESSAGES["rain"][:300]])
def test_a_damaged_file_is_refused(data: bytes) -> None:
    with pytest.raises(GribError):
        read_field(data, RAIN)


def test_rain_that_is_an_average_is_refused() -> None:
    rain = MESSAGES["rain"]
    product = rain.index(struct.pack(">IB", 58, 4))
    assert rain[product + 46] == 1
    with pytest.raises(GribError, match="intervalo"):
        read_field(rain[: product + 46] + b"\x00" + rain[product + 47 :], RAIN)


def test_clouds_of_a_single_layer_are_refused() -> None:
    clouds = MESSAGES["clouds"]
    product = clouds.index(struct.pack(">IB", 58, 4))
    assert clouds[product + 22] == 10  # a atmosfera inteira
    with pytest.raises(GribError, match="altura"):
        read_field(clouds[: product + 22] + b"\xd6" + clouds[product + 23 :], CLOUDS)
