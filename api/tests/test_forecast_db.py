"""SQL da previsão, num Postgres descartável (ver ``test_db.py``)."""
from __future__ import annotations

import asyncio
import os
from datetime import date, datetime, timedelta, timezone

import numpy as np
import psycopg
import pytest

from app.db import connect
from app.forecast import DayCells, Stored, pack_probability, pack_weather, unpack_probability
from app.forecast_db import PostgresForecastStore
from app.forecast_model import load_model

URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="sem TEST_DATABASE_URL")

DAY = date(2026, 12, 30)
AT = datetime(2026, 12, 31, 4, tzinfo=timezone.utc)
CELLS = load_model().cells[:3]
FOUND = DayCells(CELLS[:2], np.array([3, 7], np.int32), np.array([1.5, 80.25], np.float32), {"N20": 4, "N21": 6})
RAIN = np.array([[0.0, 1.25, 600.5]], np.float32)
AIR = np.arange(18, dtype=np.float32).reshape(6, 3) - 5


def with_store(scenario):
    assert psycopg.conninfo.conninfo_to_dict(URL)["host"] in ("localhost", "127.0.0.1")

    async def run():
        async with connect(URL) as conn:
            store = PostgresForecastStore(conn)
            await store.apply_forecast_schema()
            await store.apply_forecast_schema()  # idempotente
            await conn.execute("TRUNCATE hex_days, forecasts, forecasts_ahead")
            return await scenario(store)

    return asyncio.run(run())


def test_the_site_reads_the_newest_forecast_that_existed_or_nothing() -> None:
    async def scenario(store: PostgresForecastStore):
        for lead in (4, 2):
            await store.save_ahead(DAY, lead, f"v1+{lead}", AT, pack_probability(np.array([0.1, 0.5, lead / 4])))
        return [await store.saved_ahead(DAY, lead) for lead in (2, 3, 4)], await store.saved_ahead(DAY - timedelta(days=1), 2)

    found, missing = with_store(scenario)
    assert [one.lead for one in found] == [2, 4, 4] and missing is None
    assert (found[0].model_version, found[0].weather_run) == ("v1+2", AT)
    assert unpack_probability(found[0].probability).tolist() == [0.1, 0.5, 0.5]


def test_the_two_halves_of_a_day_arrive_in_any_order_and_come_back_equal() -> None:
    async def scenario(store: PostgresForecastStore):
        await store.save_weather(DAY, pack_weather(RAIN), pack_weather(AIR), "v1")
        before = await store.stored_days(DAY, DAY, "v1")
        await store.save_detections(DAY, FOUND, AT)
        old = DAY - timedelta(days=5)
        await store.save_detections(old, FOUND, AT)
        both = await store.stored_days(old, DAY, "v1")
        other = await store.stored_days(DAY, DAY, "v2")
        return before, both, other, await store.history(old, DAY, DAY, DAY, 3), old

    before, both, other, history, old = with_store(scenario)
    assert before == {DAY: Stored(None, True, True)}
    assert both == {old: Stored(FOUND.by_satellite, False, False), DAY: Stored(FOUND.by_satellite, True, True)}
    assert other == {DAY: Stored(FOUND.by_satellite, False, False)}  # o clima de outra versão do modelo não serve
    assert all(np.array_equal(getattr(history.days[DAY], name), getattr(FOUND, name)) for name in ("cells", "counts", "power"))
    assert history.older[old].tolist() == CELLS[:2].tolist() and list(history.days) == [DAY]
    assert np.array_equal(history.rain[DAY], RAIN[0]) and np.array_equal(history.air[DAY], AIR)


def test_a_new_collection_replaces_only_the_detections() -> None:
    async def scenario(store: PostgresForecastStore):
        await store.save_weather(DAY, pack_weather(RAIN), pack_weather(AIR), "v1")
        await store.save_detections(DAY, FOUND, AT)
        await store.save_detections(DAY, DayCells(CELLS[2:], np.array([99], np.int32), np.array([2.0], np.float32), {"N20": 99, "N21": 0}), AT)
        return await store.stored_days(DAY, DAY, "v1"), await store.history(DAY, DAY, DAY, DAY, 3)

    stored, history = with_store(scenario)
    assert stored == {DAY: Stored({"N20": 99, "N21": 0}, True, True)} and history.days[DAY].cells.tolist() == CELLS[2:].tolist()


def test_a_forecast_is_written_once() -> None:
    async def scenario(store: PostgresForecastStore):
        first = await store.save_forecast(DAY, "v1", AT, pack_probability(np.array([0.1234, 1.0])))
        second = await store.save_forecast(DAY, "v1", AT, pack_probability(np.array([0.9, 0.9])))
        cursor = await store.conn.execute("SELECT probability FROM forecasts", binary=True)
        return first, second, await store.has_forecast(DAY), await store.has_forecast(DAY + timedelta(days=1)), (await cursor.fetchall())

    first, second, has, next_day, rows = with_store(scenario)
    assert (first, second, has, next_day, len(rows)) == (True, False, True, False, 1)
    assert unpack_probability(bytes(rows[0]["probability"])).tolist() == [0.1234, 1.0]


def test_the_next_days_are_written_once_for_each_distance() -> None:
    async def scenario(store: PostgresForecastStore):
        packed = pack_probability(np.array([0.5]))
        done = [await store.save_ahead(DAY, lead, "v1", AT, packed) for lead in (2, 3, 2)]
        stored = [await store.leads_stored(DAY - timedelta(days=n)) for n in (1, 2, 3)]
        with pytest.raises(psycopg.errors.CheckViolation):
            await store.save_ahead(DAY, 1, "v1", AT, packed)
        return done, stored, await store.has_forecast(DAY)

    assert with_store(scenario) == ([True, True, False], [set(), {2}, {3}], False)


def test_the_cleaning_removes_old_weather_and_never_detections() -> None:
    days = [DAY - timedelta(days=n) for n in (0, 10, 70)]

    async def scenario(store: PostgresForecastStore):
        for day in days:
            await store.save_weather(day, pack_weather(RAIN), pack_weather(AIR), "v1")
            await store.save_detections(day, FOUND, AT)
        await store.purge_weather(DAY - timedelta(days=60), DAY - timedelta(days=7))
        return await store.stored_days(days[-1], DAY, "v1")

    assert with_store(scenario) == {days[0]: Stored(FOUND.by_satellite, True, True), days[1]: Stored(FOUND.by_satellite, True, False), days[2]: Stored(FOUND.by_satellite, False, False)}
