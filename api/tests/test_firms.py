"""Cliente FIRMS com CSV real (2026-12-21, sem a chave) e transporte falso: sem rede."""
from __future__ import annotations

import asyncio
import logging
import traceback
from datetime import date, datetime, timezone
from pathlib import Path

import httpx
import pytest

from app import firms
from app.firms import FirmsError, fetch_world, parse_csv

FIXTURES = Path(__file__).parent / "fixtures"
CSV20 = (FIXTURES / "firms_noaa20_sample.csv").read_text(encoding="utf-8")
CSV21 = (FIXTURES / "firms_noaa21_sample.csv").read_text(encoding="utf-8")
HEADER = CSV20.splitlines()[0]
ROW = CSV20.splitlines()[1]
KEY = "fake-key-for-tests"
DAY = date(2026, 12, 21)


def use_transport(monkeypatch: pytest.MonkeyPatch, handler) -> None:
    monkeypatch.setenv("FIRMS_MAP_KEY", KEY)
    real = httpx.AsyncClient
    monkeypatch.setattr(
        firms.httpx, "AsyncClient", lambda **kwargs: real(**kwargs, transport=httpx.MockTransport(handler))
    )


def test_real_csv_is_fully_valid() -> None:
    for text in (CSV20, CSV21):
        detections, invalid = parse_csv(text)
        assert invalid == 0
        assert len(detections) == len(text.splitlines()) - 1


def test_time_without_leading_zeros_is_utc() -> None:
    first = parse_csv(CSV20)[0][0]
    assert ",2026-12-21,5," in ROW
    assert first.acquired_at == datetime(2026, 12, 21, 0, 5, tzinfo=timezone.utc)


@pytest.mark.parametrize("column, value", [(0, "95"), (1, "181"), (12, "nan"), (12, "-1"), (12, ""), (9, "x"), (6, "2460")])
def test_bad_rows_are_counted_not_plotted(column: int, value: str) -> None:
    fields = ROW.split(",")
    fields[column] = value
    detections, invalid = parse_csv("\n".join([HEADER, ROW, ROW, ",".join(fields)]))
    assert (len(detections), invalid) == (2, 1)


def test_schema_change_fails() -> None:
    with pytest.raises(FirmsError):
        parse_csv(CSV20.replace("frp", "power", 1))
    with pytest.raises(FirmsError):
        parse_csv("Invalid MAP_KEY.")
    with pytest.raises(FirmsError):
        parse_csv(f"{HEADER}\nx,y\nx,y")


def test_renamed_category_fails() -> None:
    """Um código novo em 4% das linhas (a fatia de ``h``) não pode sumir do mapa em silêncio."""
    renamed = ROW.replace(",l,", ",low,")
    with pytest.raises(FirmsError):
        parse_csv("\n".join([HEADER, *[ROW] * 960, *[renamed] * 40]))
    detections, invalid = parse_csv("\n".join([HEADER, *[ROW] * 9995, *[renamed] * 5]))
    assert (len(detections), invalid) == (9995, 5)


def test_unreadable_csv_is_a_firms_error() -> None:
    with pytest.raises(FirmsError):
        parse_csv("x" * 200_000)
    with pytest.raises(FirmsError):
        parse_csv(f"{HEADER}\n{'x' * 200_000}")


def test_slow_source_hits_the_total_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200, text=CSV20)

    use_transport(monkeypatch, slow)
    monkeypatch.setattr(firms, "FIRMS_DEADLINE_SECONDS", 0.05)
    with pytest.raises(FirmsError, match="tempo esgotado"):
        asyncio.run(fetch_world(day=DAY))


def test_header_only_is_an_empty_day() -> None:
    assert parse_csv(HEADER + "\n") == ([], 0)


def test_fetch_joins_both_satellites_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return httpx.Response(200, text=CSV20 if "NOAA20" in request.url.path else CSV21)

    use_transport(monkeypatch, handler)
    detections, invalid = asyncio.run(fetch_world(day=DAY, day_range=2))
    assert sorted(paths) == [
        f"/api/area/csv/{KEY}/VIIRS_NOAA20_NRT/world/2/2026-12-21",
        f"/api/area/csv/{KEY}/VIIRS_NOAA21_NRT/world/2/2026-12-21",
    ]
    assert {detection.satellite for detection in detections} == {"N20", "N21"}
    assert detections == sorted(detections, key=lambda detection: detection.acquired_at)
    assert invalid == 0


def test_one_satellite_down_fails_everything(monkeypatch: pytest.MonkeyPatch) -> None:
    use_transport(
        monkeypatch,
        lambda request: httpx.Response(200, text=CSV20) if "NOAA20" in request.url.path else httpx.Response(500),
    )
    with pytest.raises(FirmsError):
        asyncio.run(fetch_world(day=DAY))


@pytest.mark.parametrize("failure", ["status", "timeout", "network", "body"])
def test_key_never_leaks(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, failure: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if failure == "timeout":
            raise httpx.ReadTimeout(f"timeout em {request.url}", request=request)
        if failure == "network":
            raise httpx.ConnectError(f"falha em {request.url}", request=request)
        return httpx.Response(400 if failure == "status" else 200, text=f"erro para {request.url}")

    use_transport(monkeypatch, handler)
    # Só o root: o módulo já elevou o nível do logger do httpx, e é isso que se testa.
    caplog.set_level(logging.INFO)
    with pytest.raises(FirmsError) as caught:
        asyncio.run(fetch_world(day=DAY))
    assert KEY not in "".join(traceback.format_exception(caught.value))
    assert KEY not in caplog.text


@pytest.mark.parametrize("day_range", [0, 6])
def test_day_range_is_bounded(day_range: int) -> None:
    with pytest.raises(ValueError):
        asyncio.run(fetch_world(day=DAY, day_range=day_range))


def test_short_long_and_blank_rows() -> None:
    cut = ROW.rsplit(",", 1)[0]
    detections, invalid = parse_csv("\n".join([HEADER, ROW, "", cut, ROW + ",extra"]))
    # Em branco não é registro; cortada é inválida; coluna a mais não atrapalha.
    assert (len(detections), invalid) == (2, 1)
