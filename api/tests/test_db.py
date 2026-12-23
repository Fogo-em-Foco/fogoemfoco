"""SQL de verdade, num Postgres descartável. Roda no CI; localmente, só com a variável:

    docker run -d --rm --name fogo-pg -e POSTGRES_PASSWORD=local -p 55432:5432 postgres:17-alpine
    TEST_DATABASE_URL="postgresql://postgres:local@localhost:55432/postgres?sslmode=disable" .venv/bin/pytest -q

Usa ``TEST_DATABASE_URL``, nunca ``DATABASE_URL``, e só aceita um banco local.
"""
from __future__ import annotations

import asyncio
import os
import time
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import psycopg
import pytest

from app import db
from app.daily import GlobalDay
from app.db import PostgresStore, connect

URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="sem TEST_DATABASE_URL")

DAY = date(2026, 12, 1)
GOOD = GlobalDay(
    day=DAY,
    total=120_000,
    by_satellite={"N20": 60_000, "N21": 60_000},
    by_day_night={"D": 120_000},
    by_frp_band={"0": 120_000},
    by_country={"BRA": 119_990},
    no_country=10,
    max_frp=500.0,
    invalid=0,
    raw={"VIIRS_NOAA20_NRT": b"good20", "VIIRS_NOAA21_NRT": b"good21"},
    fetched_at=datetime(2026, 12, 4, 6, tzinfo=timezone.utc),
)


def with_store(scenario):
    """Cada teste começa com as tabelas vazias."""
    assert psycopg.conninfo.conninfo_to_dict(URL)["host"] in ("localhost", "127.0.0.1")

    async def run():
        async with connect(URL) as conn:
            store = PostgresStore(conn)
            await store.apply_schema()
            await store.apply_schema()  # idempotente
            await conn.execute("TRUNCATE daily_global, raw_detections")
            return await scenario(store)

    return asyncio.run(run())


async def stored(store: PostgresStore) -> tuple[int, list[bytes]]:
    total = await (await store.conn.execute("SELECT total FROM daily_global")).fetchone()
    raw = await (await store.conn.execute("SELECT csv_gz FROM raw_detections ORDER BY source")).fetchall()
    return total["total"], [bytes(row["csv_gz"]) for row in raw]


def smaller(n20: int, n21: int) -> GlobalDay:
    return replace(
        GOOD,
        total=n20 + n21,
        by_satellite={"N20": n20, "N21": n21},
        raw={"VIIRS_NOAA20_NRT": b"new20", "VIIRS_NOAA21_NRT": b"new21"},
    )


@pytest.mark.parametrize("counts, replaced", [((3, 3), False), ((60_000, 9_000), False), ((59_000, 61_000), True)])
def test_a_collapsed_answer_never_replaces_a_good_day(counts: tuple[int, int], replaced: bool) -> None:
    async def scenario(store: PostgresStore):
        assert await store.save_day(GOOD) is True
        assert await store.save_day(smaller(*counts)) is replaced
        return await stored(store)

    expected = (sum(counts), [b"new20", b"new21"]) if replaced else (120_000, [b"good20", b"good21"])
    assert with_store(scenario) == expected


def test_a_failed_write_changes_nothing() -> None:
    async def scenario(store: PostgresStore):
        await store.save_day(GOOD)
        with pytest.raises(psycopg.errors.CheckViolation):
            await store.save_day(replace(smaller(60_000, 60_000), no_country=-1))
        return await stored(store)

    assert with_store(scenario) == (120_000, [b"good20", b"good21"])


def test_a_day_is_settled_only_when_collected_from_the_third_day_on() -> None:
    async def scenario(store: PostgresStore):
        early = datetime(2026, 12, 3, 23, 59, tzinfo=timezone.utc)
        await store.save_day(replace(GOOD, fetched_at=early))
        before = await store.settled_days(DAY, DAY)
        await store.save_day(GOOD)
        return before, await store.settled_days(DAY, DAY)

    assert with_store(scenario) == (set(), {DAY})


def test_purge_keeps_the_limit_day_and_the_totals() -> None:
    async def scenario(store: PostgresStore):
        await store.save_day(GOOD)
        await store.save_day(replace(GOOD, day=DAY - timedelta(days=1)))
        deleted = await store.purge_raw(DAY)
        cursor = await store.conn.execute("SELECT count(*) AS n FROM daily_global")
        return deleted, (await cursor.fetchone())["n"]

    assert with_store(scenario) == (2, 2)


def test_a_blocked_write_times_out_and_closes_the_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db, "DB_OPERATION_TIMEOUT_SECONDS", 0.3)

    async def scenario(store: PostgresStore):
        await store.save_day(GOOD)
        async with connect(URL) as other, other.transaction():
            await other.execute("LOCK TABLE daily_global IN ACCESS EXCLUSIVE MODE")
            with pytest.raises(TimeoutError):
                await store.save_day(smaller(60_000, 60_000))
        assert store.alive is False
        async with connect(URL) as fresh:
            return await stored(PostgresStore(fresh))

    assert with_store(scenario) == (120_000, [b"good20", b"good21"])


def test_schema_does_not_touch_the_old_brazil_table() -> None:
    old_schema = db.SCHEMA_PATH.with_name("schema.sql").read_text(encoding="utf-8")
    # xmin muda se a definição da tabela ou de uma coluna for reescrita.
    snapshot = """
        SELECT c.xmin::text AS t, c.relrowsecurity, array_agg(a.xmin::text || a.attname ORDER BY a.attnum) AS cols,
               (SELECT array_agg(s::text) FROM daily_summary s) AS rows
        FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid
        WHERE c.relname = 'daily_summary' GROUP BY c.oid, c.xmin, c.relrowsecurity
    """

    async def scenario(store: PostgresStore):
        await store.conn.execute("DROP TABLE IF EXISTS daily_summary, daily_global, raw_detections")
        await store.conn.execute(old_schema)
        await store.conn.execute(
            "INSERT INTO daily_summary (date, total_detections, by_state, by_frp_band, is_complete)"
            """ VALUES ('2026-12-01', 5, '{"MT": 5}', '{"0": 5}', true)"""
        )
        before = await (await store.conn.execute(snapshot)).fetchone()
        await store.apply_schema()
        await store.save_day(GOOD)
        return before, await (await store.conn.execute(snapshot)).fetchone()

    before, after = with_store(scenario)
    assert before is not None and before == after
    assert "daily_summary" not in "\n".join(
        line for line in db.SCHEMA_PATH.read_text(encoding="utf-8").splitlines() if not line.startswith("--")
    )


def test_a_day_is_read_back_only_with_both_satellites() -> None:
    async def scenario(store: PostgresStore):
        await store.save_day(GOOD)
        both = await store.raw_day(DAY)
        await store.conn.execute("DELETE FROM raw_detections WHERE source = 'VIIRS_NOAA21_NRT'")
        return both, await store.raw_day(DAY), await store.raw_day(DAY - timedelta(days=1))

    both, half, missing = with_store(scenario)
    assert both is not None and both[0] == GOOD.raw
    assert (half, missing) == (None, None)


def test_a_day_is_final_only_if_both_satellites_were_collected_three_days_later() -> None:
    async def scenario(store: PostgresStore):
        await store.save_day(GOOD)
        answers = []
        for offset, only in ((2, "%"), (3, "VIIRS_NOAA20_NRT"), (3, "%")):
            await store.conn.execute(
                "UPDATE raw_detections SET fetched_at = %s WHERE source LIKE %s",
                (datetime(DAY.year, DAY.month, DAY.day, 0, 30, tzinfo=timezone.utc) + timedelta(days=offset), only),
            )
            answers.append((await store.raw_day(DAY))[1])
        return answers

    assert with_store(scenario) == [False, False, True]


def test_a_slow_read_gives_up_early_so_nasa_can_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db, "DB_READ_TIMEOUT_SECONDS", 0.2)
    monkeypatch.setattr(db, "RAW_DAY_SQL", "SELECT pg_sleep(5), %(day)s::date, %(lookback)s::int")

    async def scenario(store: PostgresStore) -> bool:
        with pytest.raises(TimeoutError):
            await store.raw_day(DAY)
        return store.alive

    started = time.monotonic()
    assert with_store(scenario) is False
    assert time.monotonic() - started < 3
