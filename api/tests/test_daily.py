"""Coleta diária global: CSV real da FIRMS, banco em memória, sem rede."""
from __future__ import annotations

import asyncio
import gzip
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import daily, main as main_module
from app.config import CRON_MAX_RECOVERED_DAYS, RAW_RETENTION_DAYS
from app.daily import GlobalDay, days_to_collect, rebuild_ready, run_daily, summarize
from app.db import UPSERT_DAY_SQL, DatabaseUnavailable, day_params
from app.firms import FirmsError, SourceCsv, parse_csv

FIXTURES = Path(__file__).parent / "fixtures"
DAY = date(2026, 12, 21)
TODAY = date(2026, 12, 22)
FETCHED = datetime(2026, 12, 22, 6, 0, tzinfo=timezone.utc)
HEADER = (FIXTURES / "firms_noaa20_sample.csv").read_text(encoding="utf-8").splitlines()[0]


def source(name: str, text: str) -> SourceCsv:
    return SourceCsv(name, text, *parse_csv(text))


def real_sources(day: date = DAY) -> list[SourceCsv]:
    return [
        source(name, (FIXTURES / file).read_text(encoding="utf-8").replace("2026-12-21", day.isoformat()))
        for name, file in [
            ("VIIRS_NOAA20_NRT", "firms_noaa20_sample.csv"),
            ("VIIRS_NOAA21_NRT", "firms_noaa21_sample.csv"),
        ]
    ]


class MemoryStore:
    """Só o contrato do job; o SQL de verdade é testado em ``test_db.py``."""

    alive = True

    def __init__(self, saved: dict[date, object] | None = None) -> None:
        self.rows: dict[date, object] = dict(saved or {})
        self.purged_before: date | None = None
        self.raw: dict[date, dict[str, bytes]] = {}
        self.ready: dict[date, tuple[bytes, datetime]] = {}

    async def settled_days(self, start: date, end: date) -> set[date]:
        return {day for day in self.rows if start <= day <= end}

    async def save_day(self, summary: GlobalDay) -> bool:
        self.rows[summary.day] = summary
        return True

    async def purge_raw(self, before: date) -> int:
        self.purged_before = before
        return 0

    async def days_without_ready(self) -> list[date]:
        return sorted(self.raw.keys() - self.ready.keys(), reverse=True)

    async def raw_with_time(self, day: date) -> tuple[dict[str, bytes], datetime] | None:
        return self.raw[day], FETCHED

    async def save_ready(self, day: date, body: bytes, fetched_at: datetime) -> None:
        self.ready[day] = (body, fetched_at)


def every_day_until(today: date) -> dict[date, object]:
    return {today - timedelta(days=offset): "antigo" for offset in range(1, RAW_RETENTION_DAYS + 1)}


def use_sources(monkeypatch: pytest.MonkeyPatch, overrides: dict[date, object] | None = None) -> list[date]:
    asked: list[date] = []

    async def fake(*, day: date):
        asked.append(day)
        value = (overrides or {}).get(day, None) or real_sources(day)
        if isinstance(value, Exception):
            raise value
        return value

    monkeypatch.setattr(daily, "fetch_sources", fake)
    return asked


# --- conta -----------------------------------------------------------------


def test_every_breakdown_adds_up_to_the_total() -> None:
    summary = summarize(DAY, real_sources(), fetched_at=FETCHED)
    assert summary is not None and summary.total == 58
    assert sum(summary.by_satellite.values()) == summary.total
    assert sum(summary.by_day_night.values()) == summary.total
    assert sum(summary.by_frp_band.values()) == summary.total
    assert sum(summary.by_country.values()) + summary.no_country == summary.total
    assert set(summary.by_frp_band) == {"0", "1", "2", "3", "4"}
    assert summary.by_country["BRA"] >= 1 and len(summary.by_country) > 5
    assert summary.max_frp == max(d.frp for s in real_sources() for d in s.detections)


def test_raw_is_the_original_csv() -> None:
    summary = summarize(DAY, real_sources(), fetched_at=FETCHED)
    assert summary is not None
    for item in real_sources():
        assert gzip.decompress(summary.raw[item.source]).decode() == item.text


def test_a_silent_satellite_is_never_a_real_drop() -> None:
    sources = [real_sources()[0], source("VIIRS_NOAA21_NRT", HEADER + "\n")]
    assert summarize(DAY, sources, fetched_at=FETCHED) is None


def test_detections_from_another_day_fail() -> None:
    with pytest.raises(FirmsError):
        summarize(DAY - timedelta(days=1), real_sources(), fetched_at=FETCHED)


def test_upsert_replaces_and_never_adds() -> None:
    sql = " ".join(UPSERT_DAY_SQL.split())
    assert "ON CONFLICT (day) DO UPDATE SET total = EXCLUDED.total" in sql
    summary = summarize(DAY, real_sources(), fetched_at=FETCHED)
    assert summary is not None
    params = day_params(summary)
    assert all(f"%({name})s" in sql for name in params)


# --- quais dias ------------------------------------------------------------


def test_only_the_last_three_days_when_nothing_is_missing() -> None:
    saved = set(every_day_until(TODAY))
    assert days_to_collect(TODAY, saved) == [TODAY - timedelta(days=n) for n in (1, 2, 3)]


def test_missing_days_are_recovered_a_few_per_run() -> None:
    saved = set(every_day_until(TODAY)) - {TODAY - timedelta(days=n) for n in (5, 9)}
    assert days_to_collect(TODAY, saved)[3:] == [TODAY - timedelta(days=n) for n in (5, 9)]
    assert len(days_to_collect(TODAY, set())) == 3 + CRON_MAX_RECOVERED_DAYS


def test_days_that_never_work_do_not_block_older_gaps() -> None:
    """Quatro dias sempre com falha e uma lacuna antiga: ela é pedida em poucos dias."""
    broken = {TODAY - timedelta(days=n) for n in (6, 7, 8, 9)}
    gap = TODAY - timedelta(days=20)
    asked: set[date] = set()
    for offset in range(3):
        today = TODAY + timedelta(days=offset)
        asked |= set(days_to_collect(today, set(every_day_until(today)) - broken - {gap}))
    assert gap in asked


@pytest.mark.parametrize(
    "new, incomplete",
    [
        ({"N20": 3, "N21": 3}, True),
        ({"N20": 60_000, "N21": 20_000}, True),  # um satélite caiu, mesmo com o outro igual
        ({"N20": 60_000}, True),
        ({"N20": 59_000, "N21": 59_500}, False),
        ({"N20": 70_000, "N21": 61_000}, False),
    ],
)
def test_a_big_drop_is_an_incomplete_answer(new: dict[str, int], incomplete: bool) -> None:
    assert daily.looks_incomplete(new, {"N20": 60_000, "N21": 60_000}) is incomplete


# --- job -------------------------------------------------------------------


def test_running_twice_gives_the_same_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    use_sources(monkeypatch)
    store = MemoryStore(every_day_until(TODAY))

    def snapshot():
        return {day: (s.total, s.by_country, s.raw) for day, s in store.rows.items() if s != "antigo"}

    asyncio.run(run_daily(store, today=TODAY))
    first = snapshot()
    asyncio.run(run_daily(store, today=TODAY))
    assert snapshot() == first and len(first) == 3
    assert store.purged_before == TODAY - timedelta(days=RAW_RETENTION_DAYS)


def test_a_bad_day_keeps_the_stored_row_and_the_others_continue(monkeypatch: pytest.MonkeyPatch) -> None:
    empty = [real_sources()[0], source("VIIRS_NOAA21_NRT", HEADER + "\n")]
    use_sources(monkeypatch, {DAY: FirmsError("a FIRMS respondeu 500"), DAY - timedelta(days=1): empty})
    store = MemoryStore(every_day_until(TODAY))
    results = asyncio.run(run_daily(store, today=TODAY))
    assert [r.status for r in results] == ["failed", "empty", "saved"]
    assert store.rows[DAY] == store.rows[DAY - timedelta(days=1)] == "antigo"


def test_kept_day_and_failed_purge_are_reported_not_raised(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    use_sources(monkeypatch)

    class Store(MemoryStore):
        async def save_day(self, summary: GlobalDay) -> bool:
            return summary.day != DAY

        async def purge_raw(self, before: date) -> int:
            raise RuntimeError("segredo")

    results = asyncio.run(run_daily(Store(every_day_until(TODAY)), today=TODAY))
    assert [r.status for r in results] == ["kept", "saved", "saved"]
    assert "2026-12-21: kept" in caplog.text and "limpeza dos brutos: RuntimeError" in caplog.text
    assert "segredo" not in caplog.text


def test_lost_connection_stops_asking_firms(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = use_sources(monkeypatch)

    class Store(MemoryStore):
        async def save_day(self, summary: GlobalDay) -> bool:
            self.alive = False
            raise TimeoutError

    results = asyncio.run(run_daily(Store(every_day_until(TODAY)), today=TODAY))
    assert [r.status for r in results] == ["failed", "postponed", "postponed"]
    assert asked == [DAY]


def test_nothing_is_purged_when_nothing_was_saved(monkeypatch: pytest.MonkeyPatch) -> None:
    down = FirmsError("a FIRMS respondeu 500")
    use_sources(monkeypatch, {TODAY - timedelta(days=n): down for n in (1, 2, 3)})
    store = MemoryStore(every_day_until(TODAY))
    asyncio.run(run_daily(store, today=TODAY))
    assert store.purged_before is None


def test_out_of_time_postpones_instead_of_being_killed(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = use_sources(monkeypatch)
    monkeypatch.setattr(daily, "CRON_BUDGET_SECONDS", -1)
    results = asyncio.run(run_daily(MemoryStore(), today=TODAY))
    assert asked == [] and {r.status for r in results} == {"postponed"}


def test_a_day_is_saved_even_without_its_ready_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_):
        raise RuntimeError("sem países")

    monkeypatch.setattr(daily, "ready_body", broken)
    summary = summarize(DAY, real_sources(), fetched_at=FETCHED)
    assert summary is not None and summary.total > 0 and summary.ready is None


def raw_day(day: date) -> dict[str, bytes]:
    summary = summarize(day, real_sources(day), fetched_at=FETCHED)
    assert summary is not None
    return summary.raw


def test_missing_ready_answers_are_rebuilt_without_firms(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = use_sources(monkeypatch)
    store = MemoryStore()
    bad = {"VIIRS_NOAA20_NRT": b"not gzip", "VIIRS_NOAA21_NRT": b"not gzip"}
    older = DAY - timedelta(days=2)
    store.raw = {DAY: raw_day(DAY), DAY - timedelta(days=1): bad, older: raw_day(older)}
    # O dia com CSV estragado não impede os outros.
    assert asyncio.run(rebuild_ready(store, started=time.monotonic())) == 2
    assert asked == [] and set(store.ready) == {DAY, older}
    expected = summarize(DAY, real_sources(), fetched_at=FETCHED)
    assert expected is not None and store.ready[DAY] == (expected.ready, FETCHED)


def test_rebuilding_stops_when_time_is_over_and_never_raises() -> None:
    store = MemoryStore()
    store.raw = {DAY: raw_day(DAY)}
    late = time.monotonic() - daily.CRON_REBUILD_BUDGET_SECONDS - 1
    assert asyncio.run(rebuild_ready(store, started=late)) == 0

    class NoTable(MemoryStore):
        async def days_without_ready(self) -> list[date]:
            raise RuntimeError("sem tabela")

    assert asyncio.run(rebuild_ready(NoTable(), started=time.monotonic())) == 0


# --- rota ------------------------------------------------------------------


def call_cron(authorization: str | None = "Bearer s3cret"):
    headers = {"Authorization": authorization} if authorization else {}
    with TestClient(main_module.app) as client:
        return client.get("/api/cron/daily", headers=headers)


def use_store(monkeypatch: pytest.MonkeyPatch, store: object) -> None:
    @asynccontextmanager
    async def fake_open_store():
        yield store

    monkeypatch.setattr(main_module, "open_store", fake_open_store)


@pytest.mark.parametrize(
    "secret, authorization, status",
    [("s3cret", None, 401), ("s3cret", "Bearer wrong", 401), (None, "Bearer ", 503)],
)
def test_cron_needs_the_secret(
    monkeypatch: pytest.MonkeyPatch, secret: str | None, authorization: str | None, status: int
) -> None:
    monkeypatch.setenv("CRON_SECRET", secret) if secret else monkeypatch.delenv("CRON_SECRET", raising=False)
    asked = use_sources(monkeypatch)
    store = MemoryStore()
    use_store(monkeypatch, store)
    assert call_cron(authorization).status_code == status
    assert asked == [] and store.rows == {}


def test_cron_saves_and_reports(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    use_sources(monkeypatch)
    store = MemoryStore()
    use_store(monkeypatch, store)
    response = call_cron()
    assert response.status_code == 200
    assert [d["status"] for d in response.json()["days"]] == ["saved"] * (3 + CRON_MAX_RECOVERED_DAYS)
    assert len(store.rows) == 3 + CRON_MAX_RECOVERED_DAYS
    assert response.json()["ready_rebuilt"] == 0


def test_cron_rebuilds_missing_ready_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    use_sources(monkeypatch)
    store = MemoryStore()
    store.raw = {DAY: raw_day(DAY)}
    use_store(monkeypatch, store)
    assert call_cron().json()["ready_rebuilt"] == 1
    assert set(store.ready) == {DAY}


def test_cron_is_502_when_nothing_was_saved(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    monkeypatch.delenv("FIRMS_MAP_KEY", raising=False)  # fetch_sources real: falha antes da rede
    use_store(monkeypatch, MemoryStore())
    response = call_cron()
    assert response.status_code == 502
    assert response.json()["days"][0]["detail"] == "FIRMS_MAP_KEY não configurada"


@pytest.mark.parametrize("failure", [DatabaseUnavailable("DATABASE_URL não configurada"), RuntimeError("segredo")])
def test_cron_without_database_never_calls_firms(monkeypatch: pytest.MonkeyPatch, failure: Exception) -> None:
    """Vale também para as tabelas ainda não criadas em produção."""
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    asked = use_sources(monkeypatch)

    class Broken(MemoryStore):
        async def settled_days(self, start: date, end: date) -> set[date]:
            raise failure

    use_store(monkeypatch, Broken())
    response = call_cron()
    assert response.status_code == 503
    assert "segredo" not in response.text
    assert asked == []
