"""Carga dos dias globais que faltam no banco (V3, Fase 2), da máquina de desenvolvimento.

Dentro de ``api/``, com ``FIRMS_MAP_KEY`` (e ``DATABASE_URL`` para gravar) no ambiente:

    set -a; source .env; set +a
    .venv/bin/python -m scripts.backfill                         # só calcula, não abre o banco
    .venv/bin/python -m scripts.backfill --write --init-schema   # grava; o autor confirma antes

Usa a mesma conta do job diário (``app.daily``). Pode ser repetido: pula dias já fechados.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import date, timedelta

from app.config import RAW_RETENTION_DAYS
from app.daily import collect_day, today_utc
from app.db import PostgresStore, connect
from app.firms import FirmsError

PAUSE_SECONDS = 1.0
RETRIES = 3


async def collect_with_retry(day: date):
    for attempt in range(1, RETRIES + 1):
        try:
            return await collect_day(day)
        except FirmsError as exc:
            if attempt == RETRIES:
                raise
            print(f"  {day} tentativa {attempt} falhou ({exc})", file=sys.stderr)
            await asyncio.sleep(2**attempt)


async def run(days: list[date], store: PostgresStore | None) -> int:
    skip = await store.settled_days(days[0], days[-1]) if store else set()
    done = problems = raw_bytes = 0
    for day in days:
        if day in skip:
            print(f"{day} já fechado, pulando")
            continue
        try:
            summary = await collect_with_retry(day)
        except FirmsError as exc:
            problems += 1
            print(f"{day} FALHOU, nada gravado: {exc}", file=sys.stderr)
            continue
        if summary is None:
            problems += 1
            print(f"{day} um satélite sem detecções, nada gravado")
            continue
        if store and not await store.save_day(summary):
            problems += 1
            print(f"{day} total={summary.total} bem menor que o guardado: mantido o anterior")
            continue
        done += 1
        size = sum(map(len, summary.raw.values()))
        raw_bytes += size
        print(
            f"{day} total={summary.total} {summary.by_satellite} países={len(summary.by_country)} "
            f"sem_país={summary.no_country} inválidas={summary.invalid} bruto={size / 1e6:.2f}MB "
            f"{'gravado' if store else '(só cálculo)'}",
            flush=True,
        )
        await asyncio.sleep(PAUSE_SECONDS)
    print(f"fim: {done} dias {'gravados' if store else 'calculados'}, {problems} com problema, {raw_bytes / 1e6:.1f} MB")
    return 1 if problems else 0


async def main(args: argparse.Namespace) -> int:
    yesterday = today_utc() - timedelta(days=1)
    end = args.end or yesterday
    start = args.start or today_utc() - timedelta(days=RAW_RETENTION_DAYS)
    if not start <= end <= yesterday:
        print("use --start <= --end, com --end em um dia UTC já fechado", file=sys.stderr)
        return 2
    days = [start + timedelta(days=offset) for offset in range((end - start).days + 1)]
    if not args.write:
        return await run(days, None)
    async with connect() as conn:
        store = PostgresStore(conn)
        if args.init_schema:
            await store.apply_schema()
            print("schema aplicado (só cria o que falta)")
        return await run(days, store)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--start", type=date.fromisoformat, help="primeiro dia UTC (AAAA-MM-DD)")
    parser.add_argument("--end", type=date.fromisoformat, help="último dia UTC, padrão ontem")
    parser.add_argument("--write", action="store_true", help="grava no banco; sem isto, só calcula")
    parser.add_argument("--init-schema", action="store_true", help="com --write, aplica db/schema_global.sql antes")
    args = parser.parse_args(argv)
    if args.init_schema and not args.write:
        parser.error("--init-schema exige --write")
    return args


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(parse_args())))
