"""Adaptador HTTP do Fogo-em-Foco.

Buscar as detecções do mundo todo na NASA FIRMS, validar e entregar um GeoJSON para a
tela. O histórico diário (#9) lê o resumo por dia já gravado no Postgres. Sem proxy de
URL arbitrária.
"""
from __future__ import annotations

import asyncio
import hmac
import os
import re
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from .cache import TtlCache
from .config import (
    CACHE_TTL_SECONDS,
    DEFAULT_HOURS,
    DEV_ORIGINS,
    FAILURE_TTL_SECONDS,
    FOCOS_MAX_DAYS,
    HISTORY_DEFAULT_DAYS,
    HISTORY_MAX_DAYS,
    MAX_HOURS,
    MIN_HOURS,
)
from .db import DatabaseUnavailable, PostgresStore, connect
from .firms import FirmsError, fetch_world
from .geojson import encode
from .history import today_in_sao_paulo

WEB_DIST = Path(__file__).resolve().parent.parent.parent / "web" / "dist"
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class State:
    cache: TtlCache | None = None


state = State()


@asynccontextmanager
async def lifespan(_: FastAPI):
    state.cache = TtlCache(CACHE_TTL_SECONDS, FAILURE_TTL_SECONDS)
    yield


app = FastAPI(title="Fogo-em-Foco API", version="0.1.0", lifespan=lifespan)

app.add_middleware(GZipMiddleware, minimum_size=800)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(DEV_ORIGINS),
    allow_methods=["GET"],
    allow_headers=["*"],
)


async def _build(hours: int | None, day: date | None) -> bytes:
    now = datetime.now(timezone.utc)
    if day is not None:
        detections, invalid = await fetch_world(day=day)
    else:
        start = now - timedelta(hours=hours or DEFAULT_HOURS)
        # A FIRMS só filtra por dia UTC: busca os dias que a janela toca e corta aqui.
        detections, invalid = await fetch_world(day=start.date(), day_range=(now.date() - start.date()).days + 1)
        detections = [detection for detection in detections if detection.acquired_at >= start]
    return await asyncio.to_thread(encode, detections, invalid=invalid, generated_at=now)


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok", "source": "NASA FIRMS"}


@app.get("/api/focos")
async def focos(
    hours: int | None = Query(default=None, ge=MIN_HOURS, le=MAX_HOURS),
    date_param: str | None = Query(default=None, alias="date"),
) -> Response:
    """Detecções do mundo todo: últimas ``hours`` horas ou um dia UTC (``date``)."""
    day: date | None = None
    if date_param is not None:
        if hours is not None:
            raise HTTPException(status_code=422, detail="use 'hours' ou 'date', não os dois")
        day = _parse_day(date_param)
    else:
        hours = hours or DEFAULT_HOURS

    assert state.cache is not None
    try:
        body = await state.cache.get_or_create(f"{hours}:{day}", lambda: _build(hours, day))
    except FirmsError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    # Sempre gzip, mesmo sem Accept-Encoding: sem compressão, a Vercel recusaria a resposta.
    return Response(body, media_type="application/geo+json", headers={"Content-Encoding": "gzip"})


def _parse_day(value: str) -> date:
    try:
        if not DATE_PATTERN.match(value):
            raise ValueError
        day = date.fromisoformat(value)
    except ValueError:
        raise HTTPException(status_code=422, detail="date deve ser YYYY-MM-DD") from None
    today = datetime.now(timezone.utc).date()
    if not today - timedelta(days=FOCOS_MAX_DAYS - 1) <= day <= today:
        raise HTTPException(status_code=422, detail=f"date deve estar nos últimos {FOCOS_MAX_DAYS} dias (UTC)")
    return day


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
    # Pausado entre as Fases 1 e 2 da V3 (DEC-023): não consulta fonte nem banco. A Fase 2
    # religa o job lendo a FIRMS e recupera estes dias.
    return JSONResponse({"status": "paused", "days": []})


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
