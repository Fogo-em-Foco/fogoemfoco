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

Dia de São Paulo = ``?data=D`` + cauda de ``?data=D+1`` (antes das 03:00Z), porque
``?data=`` é o dia UTC. Cada dia UTC é buscado uma vez e reaproveitado: a resposta de
D+1 serve de cauda para D e depois de corpo para D+1. 404 em D+1 não é falha (não há
cauda); erro de rede ou 5xx em D+1 impede gravar D, para não gravar subcontagem.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import date, datetime, timedelta, timezone

from app.brazil import BrazilMask
from app.db import PostgresStore, connect, database_url
from app.history import build_day, fetch_utc_day, today_in_sao_paulo
from app.sipam import SipamError

DEFAULT_LOOKBACK_DAYS = 170  # a janela observada em 2026-12-20 tinha ~146 dias
PAUSE_SECONDS = 1.0
RETRIES = 3
DAY_TIMEOUT_SECONDS = 120.0


async def fetch_with_retry(utc_day: date) -> list[dict] | None:
    """``?data=`` com retry e backoff em erro de rede ou 5xx. ``None`` é 404."""
    for attempt in range(1, RETRIES + 1):
        try:
            return await fetch_utc_day(utc_day, timeout=DAY_TIMEOUT_SECONDS)
        except SipamError as exc:
            if attempt == RETRIES:
                raise
            wait = 2**attempt
            print(f"  ?data={utc_day} tentativa {attempt} falhou ({exc}); nova tentativa em {wait}s", file=sys.stderr)
            await asyncio.sleep(wait)
    return None


class UtcDays:
    """Respostas de ``?data=`` já buscadas com sucesso; guarda só o necessário (D e D+1)."""

    def __init__(self) -> None:
        self._cache: dict[date, list[dict] | None] = {}

    async def get(self, utc_day: date) -> list[dict] | None:
        if utc_day not in self._cache:
            self._cache[utc_day] = await fetch_with_retry(utc_day)
            await asyncio.sleep(PAUSE_SECONDS)
        return self._cache[utc_day]

    def drop_before(self, utc_day: date) -> None:
        for key in [key for key in self._cache if key < utc_day]:
            del self._cache[key]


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
    utc = UtcDays()
    for day in days:
        if day in skip:
            # Um dia completo no banco prova que a fonte já cobria essa data.
            inside_window = True
            print(f"{day} já completo, pulando")
            continue
        try:
            raw_day = await utc.get(day)
            # 404 em D+1 volta como None: sem cauda, não é falha. Erro de rede/5xx sobe.
            raw_next = await utc.get(day + timedelta(days=1)) if raw_day is not None else None
            summary = build_day(
                day, raw_day, raw_next, mask, today=today, fetched_at=datetime.now(timezone.utc)
            )
        except SipamError as exc:
            failed += 1
            print(f"{day} FALHOU (nada gravado): {exc}", file=sys.stderr)
            continue
        finally:
            utc.drop_before(day + timedelta(days=1))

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
                f"movidos_para_d-1={summary.outside_day} {'gravado' if store else '(dry-run)'}"
            )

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
