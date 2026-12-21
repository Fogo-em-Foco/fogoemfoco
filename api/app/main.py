"""Adaptador HTTP do Fogo-em-Foco.

Buscar na SIPAM com limites, validar, filtrar o Brasil e entregar um JSON pequeno
para a tela. O histórico diário (#9) lê um resumo por dia gravado no Postgres por um
job agendado. Sem proxy de URL arbitrária.
"""
from __future__ import annotations

import hmac
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from .brazil import BrazilMask
from .cache import TtlCache
from .config import (
    CACHE_TTL_SECONDS,
    DEFAULT_HOURS,
    DEV_ORIGINS,
    HISTORY_DEFAULT_DAYS,
    HISTORY_MAX_DAYS,
    MAX_HOURS,
    MIN_HOURS,
)
from .db import DatabaseUnavailable, PostgresStore, connect
from .history import run_daily, today_in_sao_paulo
from .normalize import frp_band, normalize
from .sipam import SipamError, fetch_detections

WEB_DIST = Path(__file__).resolve().parent.parent.parent / "web" / "dist"
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class State:
    mask: BrazilMask | None = None
    cache: TtlCache | None = None


state = State()


@asynccontextmanager
async def lifespan(_: FastAPI):
    state.mask = BrazilMask.load()
    state.cache = TtlCache(CACHE_TTL_SECONDS)
    yield


app = FastAPI(title="Fogo-em-Foco API", version="0.1.0", lifespan=lifespan)

app.add_middleware(GZipMiddleware, minimum_size=800)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(DEV_ORIGINS),
    allow_methods=["GET"],
    allow_headers=["*"],
)


async def _build(hours: int | None, date: str | None) -> dict:
    assert state.mask is not None

    raw = await fetch_detections(hours=hours, date=date)
    spots, total_source = normalize(raw, state.mask)

    last = spots[-1].acquiredAt if spots else None
    return {
        "meta": {
            "source": "SIPAM/CENSIPAM",
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "lastDetectionAt": last.strftime("%Y-%m-%dT%H:%M:%SZ") if last else None,
            "totalSource": total_source,
            "totalBrazil": len(spots),
            "isSample": False,
        },
        "hotspots": [
            {
                **spot.model_dump(mode="json"),
                "frpBand": frp_band(spot.frp),
            }
            for spot in spots
        ],
    }


@app.get("/api/health")
async def health() -> dict:
    return {
        "status": "ok",
        "source": "SIPAM/CENSIPAM",
        "statesLoaded": len(state.mask.shapes) if state.mask else 0,
    }


@app.get("/api/focos")
async def focos(
    hours: int | None = Query(default=None, ge=MIN_HOURS, le=MAX_HOURS),
    date: str | None = Query(default=None),
) -> dict:
    if date is not None:
        if hours is not None:
            raise HTTPException(status_code=422, detail="use 'hours' ou 'date', não os dois")
        if not DATE_PATTERN.match(date):
            raise HTTPException(status_code=422, detail="date deve ser YYYY-MM-DD")
    else:
        hours = hours or DEFAULT_HOURS

    assert state.cache is not None
    key = f"{hours}:{date}"
    try:
        return await state.cache.get_or_create(key, lambda: _build(hours, date))
    except SipamError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@asynccontextmanager
async def open_store() -> AsyncIterator[PostgresStore]:
    """Uma conexão por requisição. Nos testes, trocada por um store em memória."""
    async with connect() as conn:
        yield PostgresStore(conn)


def _cron_authorized(authorization: str | None) -> bool:
    """Exige o Bearer que a Vercel envia no disparo: ``Authorization: Bearer <CRON_SECRET>``."""
    secret = os.environ.get("CRON_SECRET", "")
    expected = f"Bearer {secret}"
    return hmac.compare_digest((authorization or "").encode(), expected.encode())


@app.get("/api/cron/daily")
async def cron_daily(authorization: str | None = Header(default=None)) -> JSONResponse:
    # Decisão do autor (2026-12-20): sem o segredo, a rota não roda (503), para ninguém
    # disparar coletas e gravações. O deploy não quebra; o resto do app segue normal.
    if not os.environ.get("CRON_SECRET"):
        raise HTTPException(status_code=503, detail="CRON_SECRET não configurado")
    if not _cron_authorized(authorization):
        raise HTTPException(status_code=401, detail="não autorizado")
    assert state.mask is not None

    try:
        async with open_store() as store:
            results = await run_daily(store, state.mask)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"histórico indisponível: {exc}") from exc
    except Exception as exc:  # noqa: BLE001 - erro de banco fora do upsert vira 503, sem detalhe
        raise HTTPException(status_code=503, detail="histórico indisponível: erro no banco") from exc

    body = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "days": [
            {
                "date": result.date.isoformat(),
                "status": result.status,
                "total_detections": result.total_detections,
                "is_complete": result.is_complete,
                "outside_day": result.outside_day,
                "detail": result.detail,
            }
            for result in results
        ],
    }
    # Se nenhum dia foi gravado, o log da Vercel mostra o disparo como falha.
    status = 200 if any(result.status == "saved" for result in results) else 502
    return JSONResponse(body, status_code=status)


@app.get("/api/historico")
async def historico(
    dias: int = Query(default=HISTORY_DEFAULT_DAYS, ge=1, le=HISTORY_MAX_DAYS),
) -> dict:
    """Dias completos dentro dos últimos ``dias`` dias civis de São Paulo, em ordem crescente.

    Sem cache: a consulta lê no máximo 365 linhas pequenas, e o job muda a tabela
    uma vez por dia.
    """
    end = today_in_sao_paulo() - timedelta(days=1)
    start = end - timedelta(days=dias - 1)
    try:
        async with open_store() as store:
            rows = await store.complete_days(start, end)
            last = await store.last_complete_date()
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail="histórico indisponível no momento") from exc
    except Exception as exc:  # noqa: BLE001 - erro de consulta não pode derrubar o app
        raise HTTPException(status_code=503, detail="histórico indisponível no momento") from exc

    return {
        "meta": {
            "source": "SIPAM/CENSIPAM",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "days_requested": dias,
            "last_complete_date": last.isoformat() if last else None,
            "available_days": len(rows),
        },
        "days": [
            {
                "date": row["date"].isoformat(),
                "total_detections": row["total_detections"],
                "by_state": row["by_state"],
                "by_frp_band": row["by_frp_band"],
                "is_complete": row["is_complete"],
            }
            for row in rows
        ],
    }


if WEB_DIST.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
else:

    @app.get("/")
    async def root() -> dict:
        return {"app": "Fogo-em-Foco API", "docs": "/docs", "build": "web/dist ausente"}
