"""Vento: sem rede. O arquivo é real (GFS de 2026-12-19 00:00 UTC, previsão de 3 h, 1 grau), e os
valores esperados foram lidos dele pela biblioteca oficial, ecCodes 2.51."""
from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app import wind
from app.gfs import GribError, read_wind

FIXTURES = Path(__file__).parent / "fixtures"
GRIB = (FIXTURES / "gfs_wind_1deg.grib2").read_bytes()
OFFICIAL = json.loads((FIXTURES / "gfs_wind_1deg_eccodes.json").read_text())
RUN = datetime(2026, 12, 19, 0, tzinfo=timezone.utc)
VALID = RUN + timedelta(hours=3)


def test_the_reader_agrees_with_the_official_library() -> None:
    east, north, run, valid = read_wind(GRIB)
    assert (run, valid) == (RUN, VALID)
    for name, values in (("east", east), ("north", north)):
        assert values.shape == (181, 360)
        for row, column, expected in OFFICIAL[name]:
            assert values[row, column] == pytest.approx(expected, abs=1e-3)
        assert values.mean() == pytest.approx(OFFICIAL[f"{name}Mean"], abs=1e-5)


def changed(offset: int, value: int) -> bytes:
    return GRIB[:offset] + bytes([value]) + GRIB[offset + 1 :]


# Posições na primeira mensagem: 16 bytes de início, seção 1 (21), depois a grade.
GRID, PRODUCT = 16 + 21, 16 + 21 + 72
PACKING = PRODUCT + 34


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"<html>erro</html>" * 20,
        GRIB[:-1],
        GRIB[: len(GRIB) // 2],
        GRIB + b"x",
        changed(7, 1),  # outra edição do formato
        changed(GRID + 33, 0),  # outra grade
        changed(GRID + 71, 64),  # de sul para norte
        changed(PRODUCT + 10, 3),  # as componentes trocadas
        changed(PRODUCT + 22, 100),  # outra altura
        changed(PRODUCT + 27, 100),
        changed(PRODUCT + 21, 9),  # as duas componentes em horários diferentes
        changed(PACKING + 10, 0),  # outro empacotamento
        changed(PACKING + 22, 1),  # pontos ausentes
        changed(PACKING + 35, 40),  # larguras que não cabem nos dados
    ],
)
def test_anything_unexpected_is_a_failure_and_never_a_wrong_wind(data: bytes) -> None:
    with pytest.raises(GribError):
        read_wind(data)


def test_random_damage_to_the_headers_never_escapes_as_another_error() -> None:
    random = np.random.default_rng(5)
    for _ in range(300):
        try:
            read_wind(changed(int(random.integers(0, PACKING + 49)), int(random.integers(0, 256))))
        except GribError:
            pass


def test_the_time_in_the_file_must_be_the_requested_one() -> None:
    with pytest.raises(wind.WindError, match="horário"):
        wind.encode(GRIB, RUN, VALID + timedelta(hours=1))
    with pytest.raises(wind.WindError):
        wind.encode(GRIB[:-1], RUN, VALID)


def index(size: int = len(GRIB)) -> str:
    return (
        "1:0:d=2026121900:PRMSL:mean sea level:3 hour fcst:\n"
        "2:1000:d=2026121900:UGRD:10 m above ground:3 hour fcst:\n"
        f"3:{1000 + size // 2}:d=2026121900:VGRD:10 m above ground:3 hour fcst:\n"
        f"4:{1000 + size}:d=2026121900:TMP:2 m above ground:3 hour fcst:\n"
    )


@pytest.mark.parametrize("text", ["", "<html>", index().replace("VGRD", "TMP"), index(9_000_000), "1:0:d=x:UGRD:10 m above ground:"])
def test_an_unexpected_index_is_a_failure(text: str) -> None:
    assert wind.find_wind(index()) == (1000, 1000 + len(GRIB) - 1)
    with pytest.raises(wind.WindError):
        wind.find_wind(text)


class Noaa:
    """A NOAA de mentira: só tem as rodadas em ``runs``. O arquivo é sempre o mesmo, com a hora ajustada."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, *, runs: set[str] | None = None, status: int = 206) -> None:
        self.calls: list[str] = []
        self.runs, self.status = runs, status
        real = httpx.AsyncClient
        monkeypatch.setattr(wind.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(self.answer), **kw))

    def answer(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.calls.append(url)
        # .../gfs.20261219/00/atmos/gfs.t00z.pgrb2.0p25.f003
        day, hour = url.split("/gfs.")[1].split("/")[:2]
        if self.runs is not None and day + hour not in self.runs:
            return httpx.Response(404)
        if url.endswith(".idx"):
            return httpx.Response(200, text=index())
        assert request.headers["Range"] == f"bytes=1000-{1000 + len(GRIB) - 1}"
        return httpx.Response(self.status, content=self.file(day + hour, int(url[-3:])))

    @staticmethod
    def file(run: str, ahead: int) -> bytes:
        half = int.from_bytes(GRIB[8:16], "big")
        data = bytearray(GRIB)
        when = datetime.strptime(run, "%Y%m%d%H")
        for start in (0, half):
            data[start + 28 : start + 33] = when.year.to_bytes(2, "big") + bytes([when.month, when.day, when.hour])
            data[start + PRODUCT + 18 : start + PRODUCT + 22] = ahead.to_bytes(4, "big")
        return bytes(data)


NOW = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)


def ask(client: TestClient, time: datetime) -> httpx.Response:
    return client.get("/api/vento", params={"time": f"{time:%Y-%m-%dT%H}"})


def test_the_current_hour_comes_from_a_run_already_published(monkeypatch: pytest.MonkeyPatch) -> None:
    noaa = Noaa(monkeypatch)
    with TestClient(main_module.app) as client:
        answers = [ask(client, NOW) for _ in range(3)]
    body = answers[0].json()
    assert datetime.fromisoformat(body["time"]) == NOW
    assert timedelta(hours=4) <= datetime.now(timezone.utc) - datetime.fromisoformat(body["run"]) < timedelta(hours=11)
    assert answers[0].headers["Vercel-CDN-Cache-Control"] == "public, s-maxage=3600"
    # Índice e pedaço, uma vez só para as três visitas.
    assert len(noaa.calls) == 2
    assert all(call.startswith("https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.") for call in noaa.calls)

    values = np.frombuffer(base64.b64decode(body["wind"]), np.int8).reshape(2, 181, 360) * body["step"]
    for row, column, expected in OFFICIAL["east"]:
        assert values[0, row, column] == pytest.approx(expected, abs=0.36)


def test_a_past_day_uses_the_noon_run_and_stays_cached_longer(monkeypatch: pytest.MonkeyPatch) -> None:
    Noaa(monkeypatch)
    noon = (NOW - timedelta(days=6)).replace(hour=12)
    with TestClient(main_module.app) as client:
        answer = ask(client, noon)
    assert datetime.fromisoformat(answer.json()["run"]) == datetime.fromisoformat(answer.json()["time"]) == noon
    assert "s-maxage=604800" in answer.headers["Vercel-CDN-Cache-Control"]


def test_a_late_run_falls_back_to_the_previous_one(monkeypatch: pytest.MonkeyPatch) -> None:
    noon = (NOW - timedelta(days=6)).replace(hour=12)
    noaa = Noaa(monkeypatch, runs={f"{noon - timedelta(hours=6):%Y%m%d%H}"})
    with TestClient(main_module.app) as client:
        answer = ask(client, noon)
    assert datetime.fromisoformat(answer.json()["time"]) == noon
    assert noaa.calls[-1].endswith("/06/atmos/gfs.t06z.pgrb2.0p25.f006")


@pytest.mark.parametrize("options", [{"runs": set()}, {"status": 200}, {"status": 403}, {"status": 500}])
def test_a_failure_answers_503_without_details_or_cache(monkeypatch: pytest.MonkeyPatch, options: dict) -> None:
    noaa = Noaa(monkeypatch, **options)
    with TestClient(main_module.app) as client:
        answers = [ask(client, NOW) for _ in range(3)]
        assert client.get("/api/health").status_code == 200
    assert [answer.status_code for answer in answers] == [503] * 3
    assert "Vercel-CDN-Cache-Control" not in answers[0].headers
    assert answers[0].json() == {"detail": "vento indisponível"}
    assert len(noaa.calls) <= 3


@pytest.mark.parametrize(
    "time",
    [
        "", f"{NOW:%Y-%m-%dT%H}\n", "2026-12-19", "2026-12-19T25", "2026-02-30T12", "2020-01-01T12", "../../etc",
        f"{NOW + timedelta(hours=5):%Y-%m-%dT%H}",
        f"{(NOW - timedelta(days=5)).replace(hour=13):%Y-%m-%dT%H}",
        f"{NOW - timedelta(days=40):%Y-%m-%dT12}",
    ],
)
def test_only_now_and_the_noon_of_past_days_are_served(monkeypatch: pytest.MonkeyPatch, time: str) -> None:
    noaa = Noaa(monkeypatch)
    with TestClient(main_module.app) as client:
        assert client.get("/api/vento", params={"time": time}).status_code == 422
    assert noaa.calls == []
