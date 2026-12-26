"""SQL da previsão diária (V4), nas tabelas de ``db/schema_forecast.sql``. Só o backend fala com o banco."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from psycopg.types.json import Jsonb

from .config import DB_READ_TIMEOUT_SECONDS
from .db import PostgresStore
from .forecast import DayCells, History, Stored, pack_cells, unpack_cells, unpack_day, unpack_weather
from .forecast_layer import SavedForecast

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "db" / "schema_forecast.sql"

STORED_SQL = """
SELECT day, by_satellite, rain IS NOT NULL AND weather_version = %(version)s AS weather,
       air IS NOT NULL AND weather_version = %(version)s AS air
FROM hex_days WHERE day BETWEEN %(first)s AND %(last)s
"""

SAVE_DETECTIONS_SQL = """
INSERT INTO hex_days (day, cells, amounts, by_satellite, detections_at)
VALUES (%(day)s, %(cells)s, %(amounts)s, %(by_satellite)s, %(at)s)
ON CONFLICT (day) DO UPDATE SET
    cells = EXCLUDED.cells, amounts = EXCLUDED.amounts, by_satellite = EXCLUDED.by_satellite,
    detections_at = EXCLUDED.detections_at
"""

SAVE_WEATHER_SQL = """
INSERT INTO hex_days (day, rain, air, weather_version) VALUES (%(day)s, %(rain)s, %(air)s, %(version)s)
ON CONFLICT (day) DO UPDATE SET rain = EXCLUDED.rain, air = EXCLUDED.air, weather_version = EXCLUDED.weather_version
"""

# Só o necessário de cada dia: antes da janela, os hexágonos; nela, tudo; o ar, só dos últimos dias.
HISTORY_SQL = """
SELECT day, cells,
       CASE WHEN day >= %(window)s THEN amounts END AS amounts,
       CASE WHEN day >= %(window)s THEN rain END AS rain,
       CASE WHEN day >= %(air)s THEN air END AS air
FROM hex_days WHERE day BETWEEN %(first)s AND %(last)s
"""

# Uma previsão gravada não muda: ela vale pelo que se sabia naquela hora.
SAVE_FORECAST_SQL = """
INSERT INTO forecasts (day, model_version, weather_run, probability)
VALUES (%(day)s, %(version)s, %(run)s, %(probability)s) ON CONFLICT (day) DO NOTHING
"""

SAVE_AHEAD_SQL = """
INSERT INTO forecasts_ahead (day, lead, model_version, weather_run, probability)
VALUES (%(day)s, %(lead)s, %(version)s, %(run)s, %(probability)s) ON CONFLICT (day, lead) DO NOTHING
"""

READ_AHEAD_SQL = """
SELECT model_version, weather_run, probability, lead FROM forecasts_ahead
WHERE day = %s AND lead >= %s ORDER BY lead LIMIT 1
"""

PURGE_SQL = """
UPDATE hex_days SET air = NULL, rain = CASE WHEN day < %(rain)s THEN NULL ELSE rain END
WHERE day < %(air)s AND (air IS NOT NULL OR (day < %(rain)s AND rain IS NOT NULL))
"""


class PostgresForecastStore(PostgresStore):
    """Implementa ``ForecastStore`` sobre uma conexão aberta, com os prazos de ``PostgresStore``."""

    async def has_forecast(self, day: date) -> bool:
        async def query() -> bool:
            return await (await self.conn.execute("SELECT 1 FROM forecasts WHERE day = %s", (day,))).fetchone() is not None

        return await self._limited(query())

    async def stored_days(self, first: date, last: date, version: str) -> dict[date, Stored]:
        async def query() -> dict[date, Stored]:
            cursor = await self.conn.execute(STORED_SQL, {"first": first, "last": last, "version": version})
            return {row["day"]: Stored(row["by_satellite"], bool(row["weather"]), bool(row["air"])) for row in await cursor.fetchall()}

        return await self._limited(query())

    async def save_detections(self, day: date, found: DayCells, fetched_at: datetime) -> None:
        params = {"day": day, "cells": pack_cells(found.cells), "amounts": found.amounts(), "by_satellite": Jsonb(found.by_satellite), "at": fetched_at}
        await self._limited(self.conn.execute(SAVE_DETECTIONS_SQL, params))

    async def save_weather(self, day: date, rain: bytes, air: bytes | None, version: str) -> None:
        await self._limited(self.conn.execute(SAVE_WEATHER_SQL, {"day": day, "rain": rain, "air": air, "version": version}))

    async def history(self, first: date, window: date, air: date, last: date, cells: int) -> History:
        async def query() -> list[dict]:
            params = {"first": first, "window": window, "air": air, "last": last}
            return await (await self.conn.execute(HISTORY_SQL, params, binary=True)).fetchall()

        found = History()
        for row in await self._limited(query()):
            day = row["day"]
            if row["amounts"] is not None:
                found.days[day] = unpack_day(row["cells"], row["amounts"])
            elif row["cells"] is not None:
                found.older[day] = unpack_cells(row["cells"])
            if row["rain"] is not None:
                found.rain[day] = unpack_weather(row["rain"], cells)[0]
            if row["air"] is not None:
                found.air[day] = unpack_weather(row["air"], cells)
        return found

    async def save_forecast(self, day: date, version: str, run: datetime, probability: bytes) -> bool:
        params = {"day": day, "version": version, "run": run, "probability": probability}
        return (await self._limited(self.conn.execute(SAVE_FORECAST_SQL, params))).rowcount == 1

    async def saved_ahead(self, day: date, lead: int) -> SavedForecast | None:
        """A previsão mais recente de ``day`` feita ``lead`` dias antes ou mais: nunca com dados posteriores."""

        async def query() -> dict | None:
            return await (await self.conn.execute(READ_AHEAD_SQL, (day, lead), binary=True)).fetchone()

        row = await self._limited(query(), DB_READ_TIMEOUT_SECONDS)
        return SavedForecast(**row) if row else None

    async def leads_stored(self, last: date) -> set[int]:
        """As distâncias já gravadas com dados até ``last``."""

        async def query() -> set[int]:
            cursor = await self.conn.execute("SELECT lead FROM forecasts_ahead WHERE day - lead = %s", (last,))
            return {row["lead"] for row in await cursor.fetchall()}

        return await self._limited(query())

    async def save_ahead(self, day: date, lead: int, version: str, run: datetime, probability: bytes) -> bool:
        params = {"day": day, "lead": lead, "version": version, "run": run, "probability": probability}
        return (await self._limited(self.conn.execute(SAVE_AHEAD_SQL, params))).rowcount == 1

    async def purge_weather(self, rain_before: date, air_before: date) -> None:
        await self._limited(self.conn.execute(PURGE_SQL, {"rain": rain_before, "air": air_before}))

    async def apply_forecast_schema(self) -> None:
        async with self.conn.transaction():
            await self.conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
