"""Acesso ao Postgres (Supabase) do histórico diário. Só o backend fala com o banco.

Conexão pelo pooler do Supabase em transaction mode (porta 6543): o PgBouncer não
suporta prepared statements, por isso ``prepare_threshold=None``. Uma conexão por
requisição; numa função serverless não há processo longo para manter um pool.
"""
from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import AsyncIterator

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .config import DB_CONNECT_TIMEOUT_SECONDS
from .history import DaySummary

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "db" / "schema.sql"

UPSERT_SQL = """
INSERT INTO daily_summary
    (date, total_detections, total_source, by_state, by_frp_band, is_complete, fetched_at)
VALUES
    (%(date)s, %(total_detections)s, %(total_source)s, %(by_state)s, %(by_frp_band)s,
     %(is_complete)s, %(fetched_at)s)
ON CONFLICT (date) DO UPDATE SET
    total_detections = EXCLUDED.total_detections,
    total_source     = EXCLUDED.total_source,
    by_state         = EXCLUDED.by_state,
    by_frp_band      = EXCLUDED.by_frp_band,
    is_complete      = EXCLUDED.is_complete,
    fetched_at       = EXCLUDED.fetched_at,
    updated_at       = now()
"""

RANGE_SQL = """
SELECT date, total_detections, by_state, by_frp_band, is_complete
FROM daily_summary
WHERE is_complete AND date >= %(start)s AND date <= %(end)s
ORDER BY date
"""

LAST_COMPLETE_SQL = "SELECT max(date) AS last FROM daily_summary WHERE is_complete"

COMPLETE_DATES_SQL = """
SELECT date FROM daily_summary
WHERE is_complete AND date >= %(start)s AND date <= %(end)s
"""


class DatabaseUnavailable(RuntimeError):
    """Sem DATABASE_URL ou sem conexão. O resto do app segue funcionando."""


def database_url() -> str | None:
    return os.environ.get("DATABASE_URL") or None


def upsert_params(summary: DaySummary) -> dict:
    return {
        "date": summary.date,
        "total_detections": summary.total_detections,
        "total_source": summary.total_source,
        "by_state": Jsonb(summary.by_state),
        "by_frp_band": Jsonb(summary.by_frp_band),
        "is_complete": summary.is_complete,
        "fetched_at": summary.fetched_at,
    }


@asynccontextmanager
async def connect(url: str | None = None) -> AsyncIterator[psycopg.AsyncConnection]:
    url = url or database_url()
    if not url:
        raise DatabaseUnavailable("DATABASE_URL não configurada")

    options: dict = {
        "connect_timeout": DB_CONNECT_TIMEOUT_SECONDS,
        "prepare_threshold": None,
        "row_factory": dict_row,
        # Cada upsert é um comando só, atômico; sem transação aberta segurando o pooler.
        "autocommit": True,
    }
    try:
        if "sslmode" not in conninfo_to_dict(url):
            options["sslmode"] = "require"
    except psycopg.ProgrammingError as exc:
        # Nunca repetir a connection string na mensagem: ela carrega a senha.
        raise DatabaseUnavailable("DATABASE_URL inválida") from exc

    try:
        conn = await psycopg.AsyncConnection.connect(url, **options)
    except psycopg.Error as exc:
        raise DatabaseUnavailable(f"falha ao conectar: {exc.__class__.__name__}") from exc

    try:
        yield conn
    finally:
        await conn.close()


class PostgresStore:
    """Implementa ``SummaryStore`` sobre uma conexão aberta."""

    def __init__(self, conn: psycopg.AsyncConnection) -> None:
        self.conn = conn
        # O job grava D-1..D-3 em paralelo; uma conexão executa um comando por vez.
        self._lock = asyncio.Lock()

    async def upsert(self, summary: DaySummary) -> None:
        async with self._lock:
            await self.conn.execute(UPSERT_SQL, upsert_params(summary))

    async def complete_days(self, start: date, end: date) -> list[dict]:
        cursor = await self.conn.execute(RANGE_SQL, {"start": start, "end": end})
        return list(await cursor.fetchall())

    async def last_complete_date(self) -> date | None:
        cursor = await self.conn.execute(LAST_COMPLETE_SQL)
        row = await cursor.fetchone()
        return row["last"] if row else None

    async def complete_dates(self, start: date, end: date) -> set[date]:
        cursor = await self.conn.execute(COMPLETE_DATES_SQL, {"start": start, "end": end})
        return {row["date"] for row in await cursor.fetchall()}

    async def apply_schema(self) -> None:
        async with self.conn.transaction():
            await self.conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
