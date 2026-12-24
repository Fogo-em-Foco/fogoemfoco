"""Acesso ao Postgres (Supabase): coleta diária global, dias guardados e respostas prontas. Só o backend fala com o banco.

Conexão pelo pooler do Supabase em transaction mode (porta 6543): o PgBouncer não
suporta prepared statements, por isso ``prepare_threshold=None``. Uma conexão por
requisição; numa função serverless não há processo longo para manter um pool.
"""
from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, AsyncIterator, Coroutine, TypeVar

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .config import (
    CRON_LOOKBACK_DAYS,
    DB_CONNECT_TIMEOUT_SECONDS,
    DB_OPERATION_TIMEOUT_SECONDS,
    DB_READ_TIMEOUT_SECONDS,
    FIRMS_SOURCES,
)
from .daily import GlobalDay, looks_incomplete
from .geojson import RESPONSE_VERSION

T = TypeVar("T")
logger = logging.getLogger(__name__)

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "db" / "schema_global.sql"

UPSERT_DAY_SQL = """
INSERT INTO daily_global
    (day, total, by_satellite, by_day_night, by_frp_band, by_country, no_country, max_frp, invalid, fetched_at)
VALUES
    (%(day)s, %(total)s, %(by_satellite)s, %(by_day_night)s, %(by_frp_band)s, %(by_country)s,
     %(no_country)s, %(max_frp)s, %(invalid)s, %(fetched_at)s)
ON CONFLICT (day) DO UPDATE SET
    total        = EXCLUDED.total,
    by_satellite = EXCLUDED.by_satellite,
    by_day_night = EXCLUDED.by_day_night,
    by_frp_band  = EXCLUDED.by_frp_band,
    by_country   = EXCLUDED.by_country,
    no_country   = EXCLUDED.no_country,
    max_frp      = EXCLUDED.max_frp,
    invalid      = EXCLUDED.invalid,
    fetched_at   = EXCLUDED.fetched_at,
    updated_at   = now()
"""

UPSERT_RAW_SQL = """
INSERT INTO raw_detections (day, source, csv_gz, fetched_at)
VALUES (%(day)s, %(source)s, %(csv_gz)s, %(fetched_at)s)
ON CONFLICT (day, source) DO UPDATE SET
    csv_gz     = EXCLUDED.csv_gz,
    fetched_at = EXCLUDED.fetched_at
"""

# Um dia só está fechado se a última coleta foi em D+3 ou depois: antes disso, o total
# pode estar incompleto e o dia continua na fila.
SETTLED_DAYS_SQL = """
SELECT day FROM daily_global
WHERE day >= %(start)s AND day <= %(end)s
  AND (fetched_at AT TIME ZONE 'UTC')::date >= day + %(lookback)s::int
"""

STORED_DAY_SQL = "SELECT by_satellite FROM daily_global WHERE day = %(day)s FOR UPDATE"

PURGE_RAW_SQL = "DELETE FROM raw_detections WHERE day < %(before)s"

# "settled": gravado em D+3 ou depois, a mesma regra de SETTLED_DAYS_SQL.
RAW_DAY_SQL = """
SELECT source, csv_gz, (fetched_at AT TIME ZONE 'UTC')::date >= day + %(lookback)s::int AS settled
FROM raw_detections WHERE day = %(day)s
"""

UPSERT_READY_SQL = """
INSERT INTO ready_days (day, version, body, source_fetched_at)
VALUES (%(day)s, %(version)s, %(body)s, %(fetched_at)s)
ON CONFLICT (day) DO UPDATE SET
    version           = EXCLUDED.version,
    body              = EXCLUDED.body,
    source_fetched_at = EXCLUDED.source_fetched_at
"""

# Só vale a resposta da versão atual e montada dos mesmos CSV que estão guardados, os dois.
READY_IS_CURRENT = """
r.version = %(version)s AND %(sources)s::int = (
    SELECT count(*) FROM raw_detections d WHERE d.day = r.day AND d.fetched_at = r.source_fetched_at
)
"""

READY_DAY_SQL = f"""
SELECT r.body, (r.source_fetched_at AT TIME ZONE 'UTC')::date >= r.day + %(lookback)s::int AS settled
FROM ready_days r WHERE r.day = %(day)s AND {READY_IS_CURRENT}
"""

# Dias com os dois CSV e sem resposta que valha, do mais novo para o mais antigo.
DAYS_WITHOUT_READY_SQL = f"""
SELECT w.day FROM raw_detections w
WHERE NOT EXISTS (SELECT 1 FROM ready_days r WHERE r.day = w.day AND {READY_IS_CURRENT})
GROUP BY w.day HAVING count(*) = %(sources)s::int AND min(w.fetched_at) = max(w.fetched_at)
ORDER BY w.day DESC
"""

PURGE_READY_SQL = "DELETE FROM ready_days WHERE day < %(before)s"

RAW_FETCHED_AT_SQL = "SELECT source, csv_gz, fetched_at FROM raw_detections WHERE day = %(day)s"


class DatabaseUnavailable(RuntimeError):
    """Sem DATABASE_URL ou sem conexão. O resto do app segue funcionando."""


def database_url() -> str | None:
    return os.environ.get("DATABASE_URL") or None


def day_params(summary: GlobalDay) -> dict:
    return {
        "day": summary.day,
        "total": summary.total,
        "by_satellite": Jsonb(summary.by_satellite),
        "by_day_night": Jsonb(summary.by_day_night),
        "by_frp_band": Jsonb(summary.by_frp_band),
        "by_country": Jsonb(summary.by_country),
        "no_country": summary.no_country,
        "max_frp": summary.max_frp,
        "invalid": summary.invalid,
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
        # Sem transação aberta segurando o pooler; ``save_day`` abre a sua, curta.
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
    """Implementa ``DailyStore`` e a leitura de um dia sobre uma conexão aberta."""

    def __init__(self, conn: psycopg.AsyncConnection) -> None:
        self.conn = conn

    @property
    def alive(self) -> bool:
        return not self.conn.closed

    async def _limited(
        self, operation: Coroutine[Any, Any, T], timeout: float | None = None, grace: float = 5
    ) -> T:
        """Prazo rígido. Se estourar, a conexão é fechada e o servidor desfaz a transação."""
        task = asyncio.ensure_future(operation)
        done, _ = await asyncio.wait({task}, timeout=timeout or DB_OPERATION_TIMEOUT_SECONDS)
        if not done:
            task.cancel()
            # O psycopg ainda tenta avisar o servidor; numa rede parada, não esperar por isso.
            await asyncio.wait({task}, timeout=grace)
            await self.conn.close()
            raise TimeoutError("prazo do banco esgotado")
        return task.result()

    async def settled_days(self, start: date, end: date) -> set[date]:
        """Dias gravados tarde o bastante para já terem os dados atrasados."""

        async def query() -> set[date]:
            cursor = await self.conn.execute(
                SETTLED_DAYS_SQL, {"start": start, "end": end, "lookback": CRON_LOOKBACK_DAYS}
            )
            return {row["day"] for row in await cursor.fetchall()}

        return await self._limited(query())

    async def save_day(self, summary: GlobalDay) -> bool:
        """``False`` se o guardado for bem maior: aí nada muda."""

        async def write() -> bool:
            # Brutos e totais juntos: ou o dia inteiro muda, ou nada muda.
            async with self.conn.transaction():
                cursor = await self.conn.execute(STORED_DAY_SQL, {"day": summary.day})
                stored = await cursor.fetchone()
                if stored and looks_incomplete(summary.by_satellite, stored["by_satellite"]):
                    return False
                for source, csv_gz in summary.raw.items():
                    await self.conn.execute(
                        UPSERT_RAW_SQL,
                        {"day": summary.day, "source": source, "csv_gz": csv_gz, "fetched_at": summary.fetched_at},
                    )
                await self.conn.execute(UPSERT_DAY_SQL, day_params(summary))
                return True

        if not await self._limited(write()):
            return False
        # Depois e à parte: a resposta pronta é só um atalho, e uma falha ou demora nela não pode
        # custar os originais deste dia (se estourar o prazo, a conexão cai e os dias seguintes ficam
        # para a próxima execução). Até ela entrar, a antiga não vale: a hora da coleta já é outra.
        if summary.ready is not None:
            try:
                await self.save_ready(summary.day, summary.ready, summary.fetched_at)
            except Exception as exc:  # noqa: BLE001
                logger.warning("resposta pronta de %s não gravada: %s", summary.day, exc.__class__.__name__)
        return True

    async def purge_raw(self, before: date) -> int:
        async def delete() -> int:
            deleted = (await self.conn.execute(PURGE_RAW_SQL, {"before": before})).rowcount
            await self.conn.execute(PURGE_READY_SQL, {"before": before})
            return deleted

        return await self._limited(delete())

    async def save_ready(self, day: date, body: bytes, fetched_at: datetime) -> None:
        params = {"day": day, "version": RESPONSE_VERSION, "body": body, "fetched_at": fetched_at}
        await self._limited(self.conn.execute(UPSERT_READY_SQL, params))

    async def days_without_ready(self) -> list[date]:
        async def query() -> list[date]:
            params = {"version": RESPONSE_VERSION, "sources": len(FIRMS_SOURCES)}
            cursor = await self.conn.execute(DAYS_WITHOUT_READY_SQL, params)
            return [row["day"] for row in await cursor.fetchall()]

        return await self._limited(query())

    async def raw_with_time(self, day: date) -> tuple[dict[str, bytes], datetime] | None:
        """Os dois CSV e a hora da coleta, para refazer a resposta; ``None`` se não forem da mesma coleta."""

        async def query() -> list[dict]:
            return await (await self.conn.execute(RAW_FETCHED_AT_SQL, {"day": day}, binary=True)).fetchall()

        rows = await self._limited(query())
        times = {row["fetched_at"] for row in rows}
        if {row["source"] for row in rows} != set(FIRMS_SOURCES) or len(times) != 1:
            return None
        return {row["source"]: bytes(row["csv_gz"]) for row in rows}, times.pop()

    async def ready_day(self, day: date) -> tuple[bytes, bool] | None:
        """A resposta pronta e se o dia já é definitivo; ``None`` se não houver uma que valha."""

        async def query() -> dict | None:
            params = {
                "day": day,
                "version": RESPONSE_VERSION,
                "sources": len(FIRMS_SOURCES),
                "lookback": CRON_LOOKBACK_DAYS,
            }
            return await (await self.conn.execute(READY_DAY_SQL, params, binary=True)).fetchone()

        row = await self._limited(query(), DB_READ_TIMEOUT_SECONDS, grace=0.5)
        return (bytes(row["body"]), row["settled"]) if row else None

    async def raw_day(self, day: date) -> tuple[dict[str, bytes], bool] | None:
        """O CSV de cada satélite e se o dia já é definitivo; ``None`` se faltar algum: meio dia não serve."""

        async def query() -> list[dict]:
            # Binário: em texto, cada byte do CSV comprimido viajaria como dois.
            params = {"day": day, "lookback": CRON_LOOKBACK_DAYS}
            cursor = await self.conn.execute(RAW_DAY_SQL, params, binary=True)
            return await cursor.fetchall()

        rows = {row["source"]: row for row in await self._limited(query(), DB_READ_TIMEOUT_SECONDS, grace=0.5)}
        if not all(source in rows for source in FIRMS_SOURCES):
            return None
        raw = {source: bytes(row["csv_gz"]) for source, row in rows.items()}
        return raw, all(row["settled"] for row in rows.values())

    async def apply_schema(self) -> None:
        async with self.conn.transaction():
            await self.conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
