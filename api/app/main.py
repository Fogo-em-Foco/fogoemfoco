"""Adaptador HTTP do Fogo-em-Foco.

Uma responsabilidade: buscar na SIPAM com limites, validar, filtrar o Brasil e
entregar um JSON pequeno para a tela. Sem banco, sem proxy de URL arbitrária.
"""
from __future__ import annotations

import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from .brazil import BrazilMask
from .cache import TtlCache
from .config import (
    CACHE_TTL_SECONDS,
    DEFAULT_HOURS,
    DEV_ORIGINS,
    MAX_HOURS,
    MIN_HOURS,
)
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


if WEB_DIST.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
else:

    @app.get("/")
    async def root() -> dict:
        return {"app": "Fogo-em-Foco API", "docs": "/docs", "build": "web/dist ausente"}
