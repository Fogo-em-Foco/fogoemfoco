"""Sem rede e sem chave: CSV reais da FIRMS (os mesmos do backend) e respostas simuladas."""
from __future__ import annotations

import gzip
import traceback
from datetime import date, timedelta
from pathlib import Path

import httpx
import numpy as np
import pytest

import history
from compare_versions import compare
from history import HistoryError, Window, cell_of, count_cells, windows

FIXTURES = Path(__file__).resolve().parents[2] / "api" / "tests" / "fixtures"
SAMPLE = (FIXTURES / "firms_noaa20_sample.csv").read_text(encoding="utf-8")
DAY = date(2026, 12, 21)
WINDOW = Window("N20", "VIIRS_NOAA20_NRT", DAY, 1)
KEY = "s3cret-key"


def test_the_final_version_ends_where_nasa_says() -> None:
    assert history.LAST_SP_DAY == date(2026, 9, 30)  # conferido na FIRMS em 2026-12-24


def test_a_satellite_that_stopped_is_listed() -> None:
    totals = {(satellite, day): 1000 for satellite in ("N20", "N21") for day in history._days()}
    totals["N20", DAY - timedelta(days=100)] = 499
    totals["N21", DAY - timedelta(days=50)] = 0
    totals["N21", DAY - timedelta(days=30)] = 501
    assert history.incomplete_days(totals) == [
        (DAY - timedelta(days=100), "N20", 499, 1000),
        (DAY - timedelta(days=50), "N21", 0, 1000),
    ]


@pytest.mark.parametrize("level", [0, 100])
def test_a_long_outage_does_not_hide_itself(level: int) -> None:
    totals = {(satellite, day): 1000 for satellite in ("N20", "N21") for day in history._days()}
    outage = [DAY - timedelta(days=200 + n) for n in range(20)]
    totals.update({("N21", day): level for day in outage})
    assert history.incomplete_days(totals) == [(day, "N21", level, 1000) for day in reversed(outage)]


def test_an_empty_day_is_saved_with_a_warning(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setattr(history, "DATA", tmp_path)
    window = Window("N20", "VIIRS_NOAA20_NRT", DAY, 2)
    history.fetch(client(httpx.Response(200, text=SAMPLE), [0]), KEY, window)
    assert window.path.exists() and "dias vazios: 2026-12-22" in capsys.readouterr().out


def test_windows_cover_every_day_once_and_never_mix_versions() -> None:
    for satellite in ("N20", "N21"):
        mine = [window for window in windows() if window.satellite == satellite]
        days = [day for window in mine for day in window.dates]
        assert days == [history.START + timedelta(days=n) for n in range((history.END - history.START).days + 1)]
        assert all(1 <= window.days <= 5 for window in mine)
        for window in mine:
            assert {day <= history.LAST_SP_DAY for day in window.dates} == {window.source.endswith("_SP")}


@pytest.mark.parametrize(
    "latitude, longitude, cell",
    [(-90, -180, 0), (-90, -179.51, 0), (-90, -179.5, 1), (-89.5, -180, 720), (90, 179.99, 359 * 720 + 719), (0, 180, 180 * 720)],
)
def test_cells(latitude: float, longitude: float, cell: int) -> None:
    assert cell_of(latitude, longitude) == cell


def test_real_file_is_counted_without_losing_rows() -> None:
    cells, invalid = count_cells(SAMPLE, WINDOW)
    assert invalid == 0
    assert sum(count for count, _ in cells.values()) == len(SAMPLE.splitlines()) - 1
    highest = max(float(line.split(",")[SAMPLE.splitlines()[0].split(",").index("frp")]) for line in SAMPLE.splitlines()[1:])
    assert max(power for _, power in cells.values()) == highest


@pytest.mark.parametrize(
    "text, window",
    [
        ("Invalid MAP_KEY.", WINDOW),
        ("", WINDOW),
        (SAMPLE + 'x' * 200_000, WINDOW),  # campo longo demais
        (SAMPLE + "cortada\n", WINDOW),  # mais de 1% de linhas ruins
        (SAMPLE, Window("N21", "VIIRS_NOAA21_NRT", DAY, 1)),  # outro satélite
        (SAMPLE, Window("N20", "VIIRS_NOAA20_NRT", DAY + timedelta(days=1), 1)),  # outro dia
    ],
)
def test_the_wrong_content_is_an_error_not_an_empty_day(text: str, window: Window) -> None:
    with pytest.raises(HistoryError):
        count_cells(text, window)


def client(answer: httpx.Response | Exception, used: list[int]) -> httpx.Client:
    def handle(request: httpx.Request) -> httpx.Response:
        if "mapkey_status" in str(request.url):
            return httpx.Response(200, json={"current_transactions": used.pop(0) if len(used) > 1 else used[0]})
        if isinstance(answer, Exception):
            raise answer
        return answer

    return httpx.Client(base_url=history.BASE_URL, transport=httpx.MockTransport(handle))


def test_a_good_window_is_saved_and_a_bad_one_leaves_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(history, "DATA", tmp_path)
    with pytest.raises(HistoryError):
        history.fetch(client(httpx.Response(200, text="Exceeding allowed transaction limit"), [0]), KEY, WINDOW)
    assert not list(tmp_path.rglob("*.*"))
    history.fetch(client(httpx.Response(200, text=SAMPLE), [0]), KEY, WINDOW)
    assert gzip.decompress(WINDOW.path.read_bytes()).decode() == SAMPLE
    assert not list(tmp_path.rglob("*.partial"))


@pytest.mark.parametrize("answer", [httpx.Response(403, text=KEY), httpx.ConnectError(f"/{KEY}/")])
def test_errors_never_show_the_key(answer: httpx.Response | Exception) -> None:
    with pytest.raises(HistoryError) as caught:
        history.fetch(client(answer, [0]), KEY, WINDOW)
    assert KEY not in "".join(traceback.format_exception(caught.value, capture_locals=False))


def test_it_waits_while_the_shared_quota_is_high(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []
    monkeypatch.setattr(history.time, "sleep", waits.append)
    history.wait_for_quota(client(httpx.Response(200), [4900, history.QUOTA_BUDGET, 100]), KEY)
    assert waits == [history.QUOTA_WAIT_SECONDS] * 2


def test_aggregate_adds_both_satellites(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(history, "DATA", tmp_path)
    monkeypatch.setattr(history, "START", DAY)
    monkeypatch.setattr(history, "END", DAY)
    monkeypatch.setattr(history, "windows", lambda: windows(DAY, DAY))
    with pytest.raises(HistoryError, match="faltam 2"):
        history.aggregate()
    texts = {"N20": SAMPLE, "N21": (FIXTURES / "firms_noaa21_sample.csv").read_text(encoding="utf-8")}
    for window in windows(DAY, DAY):
        window.path.parent.mkdir(exist_ok=True)
        window.path.write_bytes(gzip.compress(texts[window.satellite].encode()))
    assert history.aggregate() == 0
    rows = {name: len(text.splitlines()) - 1 for name, text in texts.items()}
    saved = np.load(tmp_path / "cells.npz")
    assert saved["count"].sum() == sum(rows.values())
    assert len(np.unique(saved["cell"])) == len(saved["cell"]) and set(saved["day"]) == {0}
    parts = [count_cells(texts[window.satellite], window)[0] for window in windows(DAY, DAY)]
    for cell, power in zip(saved["cell"].tolist(), saved["frp_max"].tolist()):
        assert power == pytest.approx(max(part.get((DAY, cell), (0, 0.0))[1] for part in parts))
    assert (tmp_path / "incomplete_days.csv").read_text() == "day,satellite,detections,typical\n"
    assert (tmp_path / "daily_totals.csv").read_text() == f"day,N20,N21\n{DAY},{rows['N20']},{rows['N21']}\n"


def test_compare_counts_cells_in_both_versions() -> None:
    final = {(DAY, 1): (5, 1.0), (DAY, 2): (1, 1.0), (DAY, 3): (3, 1.0)}
    near = {(DAY, 1): (4, 1.0), (DAY, 4): (1, 1.0)}
    assert compare(final, near) == {"sp": 9, "nrt": 5, "same_cells": 0.25, "strong_kept": 0.5}
