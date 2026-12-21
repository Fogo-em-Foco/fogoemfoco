"""Backfill do histórico diário (#9). Roda uma vez, da máquina de desenvolvimento.

Uso, dentro de ``api/``:

    # só conta, sem banco (seguro para testar):
    .venv/bin/python -m scripts.backfill --dry-run --start 2026-07-20 --end 2026-08-05

    # grava (precisa de DATABASE_URL no ambiente; o autor confirma antes):
    set -a; source .env; set +a
    .venv/bin/python -m scripts.backfill --init-schema

Usa a mesma agregação do job diário (``app.history``). Retomável: pula dias já
completos no banco. Ritmo de ~1 requisição por segundo, com retry e backoff em
erro de rede ou 5xx. 404 nunca grava nada: antes do primeiro dia com dados é
"fora da janela da fonte"; depois disso é uma lacuna, listada no fim.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import date, timedelta

from app.brazil import BrazilMask
from app.db import PostgresStore, connect, database_url
from app.history import DaySummary, collect_day, today_in_sao_paulo
from app.sipam import SipamError

DEFAULT_LOOKBACK_DAYS = 170  # a janela observada em 2026-12-20 tinha ~146 dias
PAUSE_SECONDS = 1.0
RETRIES = 3
DAY_TIMEOUT_SECONDS = 120.0


async def fetch_with_retry(day: date, mask: BrazilMask, *, today: date) -> DaySummary | None:
    for attempt in range(1, RETRIES + 1):
        try:
            return await collect_day(day, mask, today=today, timeout=DAY_TIMEOUT_SECONDS)
        except SipamError as exc:
            if attempt == RETRIES:
                raise
            wait = 2**attempt
            print(f"  {day} tentativa {attempt} falhou ({exc}); nova tentativa em {wait}s", file=sys.stderr)
            await asyncio.sleep(wait)
    return None


async def main(args: argparse.Namespace) -> int:
    today = today_in_sao_paulo()
    end = args.end or today - timedelta(days=1)
    start = args.start or end - timedelta(days=DEFAULT_LOOKBACK_DAYS - 1)
    if end >= today:
        print("--end precisa ser um dia já fechado em São Paulo", file=sys.stderr)
        return 2

    mask = BrazilMask.load()
    days = [start + timedelta(days=offset) for offset in range((end - start).days + 1)]

    if args.dry_run:
        return await run(days, mask, today=today, store=None, skip=set())

    if not database_url():
        print("DATABASE_URL não configurada; use --dry-run ou exporte a variável", file=sys.stderr)
        return 2

    async with connect() as conn:
        store = PostgresStore(conn)
        if args.init_schema:
            await store.apply_schema()
            print("schema aplicado (CREATE TABLE IF NOT EXISTS)")
        skip = await store.complete_dates(start, end)
        return await run(days, mask, today=today, store=store, skip=skip)


async def run(days: list[date], mask: BrazilMask, *, today: date, store: PostgresStore | None, skip: set[date]) -> int:
    inside_window = False
    saved = outside = failed = edge = 0
    gaps: list[date] = []
    for day in days:
        if day in skip:
            # Um dia completo no banco prova que a fonte já cobria essa data.
            inside_window = True
            print(f"{day} já completo, pulando")
            continue
        try:
            summary = await fetch_with_retry(day, mask, today=today)
        except SipamError as exc:
            failed += 1
            print(f"{day} FALHOU: {exc}", file=sys.stderr)
            await asyncio.sleep(PAUSE_SECONDS)
            continue

        if summary is None and not inside_window:
            outside += 1
            print(f"{day} 404 antes do primeiro dia com dados: fora da janela da fonte, nada gravado")
        elif summary is None:
            gaps.append(day)
            print(f"{day} 404 dentro da janela: lacuna, nada gravado")
        elif not inside_window:
            # Primeiro dia com dados: pode estar cortado no meio pela borda da janela.
            if summary.total_source > 0:
                inside_window = True
            edge += 1
            if day == days[0]:
                print("  aviso: --start já está dentro da janela; use uma data anterior para não perder este dia")
            print(f"{day} borda da janela (provavelmente parcial, fonte={summary.total_source}): nada gravado")
        else:
            check = sum(summary.by_state.values()) == sum(summary.by_frp_band.values()) == summary.total_detections
            if not check:
                print(f"{day} ERRO: somas por estado/faixa não batem com o total", file=sys.stderr)
                return 1
            if store is not None:
                await store.upsert(summary)
            saved += 1
            print(
                f"{day} total={summary.total_detections} fonte={summary.total_source} "
                f"fora_do_dia={summary.outside_day} {'gravado' if store else '(dry-run)'}"
            )
        await asyncio.sleep(PAUSE_SECONDS)

    print(f"fim: {saved} dias {'gravados' if store else 'calculados'}, {outside} fora da janela, {edge} borda, {len(gaps)} lacunas, {failed} falhas")
    if gaps:
        print("lacunas (404 dentro da janela): " + ", ".join(day.isoformat() for day in gaps))
    return 1 if failed else 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--start", type=date.fromisoformat, help="primeiro dia (AAAA-MM-DD)")
    parser.add_argument("--end", type=date.fromisoformat, help="último dia, padrão ontem em São Paulo")
    parser.add_argument("--dry-run", action="store_true", help="só busca e conta; não abre o banco")
    parser.add_argument("--init-schema", action="store_true", help="aplica db/schema.sql antes")
    return parser.parse_args(argv)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(parse_args())))
