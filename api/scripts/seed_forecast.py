"""Carga inicial da previsão (V4): os 61 dias de detecções e clima de que o modelo precisa.

Dentro de ``api/``, com ``FIRMS_MAP_KEY`` (e ``DATABASE_URL`` para gravar) no ambiente:

    set -a; source .env; set +a
    .venv/bin/python -m scripts.seed_forecast                         # só mostra o que faria
    .venv/bin/python -m scripts.seed_forecast --write --init-schema   # grava; o autor confirma antes

Usa as mesmas contas da previsão diária e só escreve em ``hex_days``. Pode ser repetido: busca só o
que falta, além dos três últimos dias.
"""
from __future__ import annotations

import argparse
import asyncio
from datetime import timedelta

from app.daily import today_utc
from app.db import connect
from app.forecast import Report, fill, needed, what_is_missing
from app.forecast_db import PostgresForecastStore
from app.forecast_model import load_model


async def main(args: argparse.Namespace) -> int:
    model, today = load_model(), today_utc()
    last = today - timedelta(days=1)
    detections, rain, air = needed(model, last)
    if not args.write:
        print(f"buscaria {len(detections)} dias de detecções, de {detections[-1]} a {last}, e {len(rain)} rodadas do clima")
        return 0
    async with connect() as conn:
        store, report = PostgresForecastStore(conn), Report(today, "failed")
        if args.init_schema:
            await store.apply_forecast_schema()
            print("schema da previsão aplicado (só cria o que falta)")
        await fill(store, model, today, report, recover=len(detections), budget=3600)
        missing = what_is_missing(await store.stored_days(detections[-1], last, model.version), model, last)
    print(*report.problems, sep="\n")
    print(f"fim: {len(detections)} dias pedidos, falta: {', '.join(missing) or 'nada'}")
    return 1 if missing else 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true", help="grava no banco; sem isto, só mostra")
    parser.add_argument("--init-schema", action="store_true", help="com --write, aplica db/schema_forecast.sql antes")
    args = parser.parse_args(argv)
    if args.init_schema and not args.write:
        parser.error("--init-schema exige --write")
    return args


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(parse_args())))
