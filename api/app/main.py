"""Adaptador HTTP do Fogo-em-Foco.

Buscar as detecções do mundo todo na NASA FIRMS, validar e entregar um GeoJSON para a
tela. Um job diário guarda no Postgres o CSV bruto e os totais globais de cada dia UTC; os
dias passados saem dele, ou da resposta que o job já deixou pronta. Sem proxy de URL arbitrária.
"""
from __future__ import annotations

import asyncio
import hmac
import logging
import os
import re
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from os import PathLike
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import Headers
from starlette.types import Scope

from .cache import TtlCache
from .config import (
    CACHE_TTL_SECONDS,
    CDN_FORECAST,
    CDN_FORECAST_MISSING,
    CDN_RECENT_DAY,
    CDN_SETTLED_DAY,
    CDN_TRACKS,
    CDN_WIND_NOW,
    CDN_WIND_PAST,
    DEFAULT_HOURS,
    DEV_ORIGINS,
    FAILURE_TTL_SECONDS,
    FOCOS_MAX_DAYS,
    MAX_HOURS,
    MIN_HOURS,
    ORBIT_TTL_SECONDS,
    WIND_PAST_HOUR,
    WIND_TTL_SECONDS,
)
from .daily import rebuild_ready, run_daily, today_utc
from .db import DatabaseUnavailable, PostgresStore, connect
from .firms import Detection, FirmsError, fetch_world, read_stored
from .geojson import encode
from .orbits import OrbitError, encode_day, fetch_orbits
from .timing import Timings
from .wind import WindError, fetch_wind

WEB_DIST = Path(__file__).resolve().parent.parent.parent / "web" / "dist"
logger = logging.getLogger(__name__)
CLOCK_SKEW = timedelta(minutes=5)
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
HOUR_PATTERN = re.compile(r"(\d{4}-\d{2}-\d{2})T([01]\d|2[0-3])")
# /en/20122026. Outros números e traços também abrem a página, que explica o formato certo.
DAY_PAGE = re.compile(r"(en|pt)/[0-9-]+")
SHARED_DAY = re.compile(r"[0-9]{8}")
# Um endereço por idioma (DEC-046). Fora destes dois (teste da Vercel, computador), os dois idiomas
# ficam no mesmo endereço. A tela tem a mesma tabela em web/src/i18n/language.ts.
SITE_HOSTS = {"pt": "fogoemfoco.ferds.dev", "en": "fireinfocus.ferds.dev"}
LANGUAGE_PAGE = re.compile(r"(en|pt)(/[0-9-]+)?")


def host_language(headers: Headers) -> str | None:
    """O idioma do endereço que a pessoa abriu, ou None se ele não for de um idioma só."""
    host = headers.get("host", "").partition(":")[0].lower()
    return next((language for language, name in SITE_HOSTS.items() if name == host), None)


class State:
    cache: TtlCache | None = None
    orbits: TtlCache | None = None
    wind: TtlCache | None = None


state = State()


@asynccontextmanager
async def lifespan(_: FastAPI):
    state.cache = TtlCache(CACHE_TTL_SECONDS, FAILURE_TTL_SECONDS)
    state.orbits = TtlCache(ORBIT_TTL_SECONDS, FAILURE_TTL_SECONDS)
    state.wind = TtlCache(WIND_TTL_SECONDS, FAILURE_TTL_SECONDS)
    yield


app = FastAPI(title="Fogo-em-Foco API", version="0.1.0", lifespan=lifespan)

app.add_middleware(GZipMiddleware, minimum_size=800)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(DEV_ORIGINS),
    allow_methods=["GET"],
    allow_headers=["*"],
)


async def _encode(detections: list[Detection], invalid: int, now: datetime, timings: Timings) -> bytes:
    body = await asyncio.to_thread(encode, detections, invalid=invalid, generated_at=now)
    timings.lap("encode")
    return body


async def _ready_day(store: PostgresStore, day: date, timings: Timings) -> tuple[bytes, bool] | None:
    """``None`` também se a leitura falhar: com a conexão viva, ainda dá para montar dos CSV."""
    try:
        ready = await store.ready_day(day)
    except Exception as exc:  # noqa: BLE001
        if not store.alive:
            raise
        logger.warning("dia %s: resposta pronta indisponível (%s)", day, exc.__class__.__name__)
        ready = None
    timings.lap("db-ready")
    return ready


async def _day_body(day: date, now: datetime, timings: Timings) -> tuple[bytes, bool]:
    """Um dia passado vem pronto do banco, ou é montado dos CSV guardados; hoje, ou um dia que
    falte no banco, vem da FIRMS. O segundo valor diz se veio do banco e já é definitivo."""
    if day > now.date():
        return await _encode([], 0, now, timings), False  # relógio do visitante adiantado: o dia ainda não começou
    if day == now.date():
        detections, invalid = await fetch_world(day=day)
        timings.lap("firms")
        return await _encode(detections, invalid, now, timings), False
    database_failed = False
    try:
        async with open_store() as store:
            timings.lap("db-connect")
            ready = await _ready_day(store, day, timings)
            if ready is not None:
                return ready
            stored = await store.raw_day(day)
        timings.lap("db-read")
        if stored is not None:
            raw, settled = stored
            detections, invalid = await asyncio.to_thread(read_stored, raw)
            timings.lap("parse")
            return await _encode(detections, invalid, now, timings), settled
    except Exception as exc:  # noqa: BLE001 - sem o banco, a FIRMS ainda responde
        database_failed = True
        timings.lap("db-failed")
        logger.warning("dia %s: banco indisponível (%s); usando a FIRMS", day, exc.__class__.__name__)
    detections, invalid = await fetch_world(day=day)
    timings.lap("firms")
    if database_failed and not detections:
        # Sem o banco não dá para afirmar que o dia não tem dados: é falha, não vazio.
        raise FirmsError("banco indisponível e a FIRMS não devolveu detecções para o dia")
    return await _encode(detections, invalid, now, timings), False


async def _build(hours: int | None, day: date | None, timings: Timings) -> tuple[bytes, dict[str, str]]:
    """O corpo e o cabeçalho da rede da Vercel, que ela consome e não repassa.

    O cabeçalho nasce com o corpo: o "hoje" montado às 23:59 não vira dia passado às 00:01.
    """
    now = datetime.now(timezone.utc)
    if day is not None:
        body, settled = await _day_body(day, now, timings)
        if day >= now.date():
            return body, {}
        return body, {"Vercel-CDN-Cache-Control": CDN_SETTLED_DAY if settled else CDN_RECENT_DAY}
    start = now - timedelta(hours=hours or DEFAULT_HOURS)
    # A FIRMS só filtra por dia UTC: busca os dias que a janela toca e corta aqui.
    detections, invalid = await fetch_world(day=start.date(), day_range=(now.date() - start.date()).days + 1)
    detections = [detection for detection in detections if detection.acquired_at >= start]
    timings.lap("firms")
    return await _encode(detections, invalid, now, timings), {}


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
    timings = Timings()
    try:
        body, headers = await state.cache.get_or_create(f"{hours}:{day}", lambda: _build(hours, day, timings))
    except FirmsError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not timings.laps:
        timings.lap("memory")  # pronta na memória, ou montada por outra requisição ao mesmo tempo
    # Sempre gzip, mesmo sem Accept-Encoding: sem compressão, a Vercel recusaria a resposta.
    fixed = {"Content-Encoding": "gzip", "Server-Timing": timings.header()}
    return Response(body, media_type="application/geo+json", headers=fixed | headers)


@app.get("/api/trajetorias")
async def trajetorias(date_param: str = Query(alias="date")) -> Response:
    """Posição dos dois satélites, minuto a minuto, num dia UTC. Só vai ao CelesTrak sem cópia em memória."""
    day = _parse_day(date_param)
    assert state.orbits is not None
    cache = state.orbits

    async def build() -> bytes:
        return await asyncio.to_thread(encode_day, await cache.get_or_create("orbits", fetch_orbits), day)

    try:
        body = await cache.get_or_create(day.isoformat(), build)
    except OrbitError as exc:
        logger.warning("trajetórias: %s", exc)
        raise HTTPException(status_code=503, detail="trajetórias indisponíveis") from exc
    headers = {"Content-Encoding": "gzip", "Vercel-CDN-Cache-Control": CDN_TRACKS}
    return Response(body, media_type="application/json", headers=headers)


@app.get("/api/vento")
async def vento(time_param: str = Query(alias="time")) -> Response:
    """Vento a 10 m numa hora UTC (``2026-12-23T17``): perto de agora, ou às 12:00 de um dia passado."""
    time, past = _parse_hour(time_param)
    assert state.wind is not None
    try:
        # O meio-dia visto hoje era previsão; no dia seguinte, vale a rodada das 12:00.
        body = await state.wind.get_or_create(f"{time_param}:{past}", lambda: fetch_wind(time))
    except WindError as exc:
        logger.warning("vento: %s", exc)
        raise HTTPException(status_code=503, detail="vento indisponível") from exc
    headers = {"Content-Encoding": "gzip", "Vercel-CDN-Cache-Control": CDN_WIND_PAST if past else CDN_WIND_NOW}
    return Response(body, media_type="application/json", headers=headers)


def _forecast_visible() -> bool:
    """Até o teste final (DEC-041, DEC-044), só no endereço de teste da Vercel. ``FORECAST_LAYER=on`` é para
    rodar no computador. Sem saber onde está, a resposta é não."""
    return os.environ.get("VERCEL_ENV") == "preview" or os.environ.get("FORECAST_LAYER") == "on"


@app.get("/api/previsao")
async def previsao(date_param: str = Query(alias="date"), ahead: int = Query(ge=1, le=3)) -> Response:
    """A previsão experimental de um dia UTC, já guardada. ``bands`` nulo: não há previsão desse dia."""
    if not _forecast_visible():
        raise HTTPException(status_code=404, detail="Not Found")
    target = _parse_day(date_param) + timedelta(days=ahead)
    from .forecast_layer import encode_forecast

    try:
        async with open_forecast() as (store, model):
            saved = await store.saved_ahead(target, ahead + 1)
        body = await asyncio.to_thread(encode_forecast, target, saved, model)
    except Exception as exc:  # noqa: BLE001 - banco fora, tabela ausente, dado de outro modelo: 503, sem detalhe
        logger.warning("previsão de %s: %s", target, exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="previsão indisponível") from exc
    newest = saved is not None and saved.lead == ahead + 1
    headers = {"Content-Encoding": "gzip", "Vercel-CDN-Cache-Control": CDN_FORECAST if newest else CDN_FORECAST_MISSING}
    return Response(body, media_type="application/json", headers=headers)


def _parse_hour(value: str) -> tuple[datetime, bool]:
    match = HOUR_PATTERN.fullmatch(value)
    if not match:
        raise HTTPException(status_code=422, detail="time deve ser YYYY-MM-DDTHH (UTC)")
    now = datetime.now(timezone.utc)
    try:
        time = datetime.fromisoformat(f"{match[1]}T{match[2]}:00:00+00:00")
    except ValueError:
        raise HTTPException(status_code=422, detail="time inválido") from None
    # Folga para o relógio do visitante e para a página que ainda mostra a hora anterior.
    if timedelta(hours=-1) <= now - time <= timedelta(hours=3):
        return time, False
    day = _parse_day(match[1])
    if day >= now.date() or time.hour != WIND_PAST_HOUR:
        raise HTTPException(status_code=422, detail=f"time deve ser a hora atual ou {WIND_PAST_HOUR}:00 de um dia passado")
    return time, True


def _parse_day(value: str) -> date:
    try:
        if not DATE_PATTERN.match(value):
            raise ValueError
        day = date.fromisoformat(value)
    except ValueError:
        raise HTTPException(status_code=422, detail="date deve ser YYYY-MM-DD") from None
    now = datetime.now(timezone.utc)
    # O relógio de quem visita pode virar o dia um pouco antes do nosso.
    latest = (now + CLOCK_SKEW).date()
    if not now.date() - timedelta(days=FOCOS_MAX_DAYS - 1) <= day <= latest:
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

    started = time.monotonic()
    try:
        async with open_store() as store:
            results = await run_daily(store)
            rebuilt = await rebuild_ready(store, started=started) if store.alive else 0
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"banco indisponível: {exc}") from exc
    except Exception as exc:  # noqa: BLE001 - erro de banco (tabela ausente, por exemplo) vira 503, sem detalhe
        logger.warning("cron: %s", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="banco indisponível: erro no banco") from exc

    body = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "days": [
            {"day": r.day.isoformat(), "status": r.status, "total": r.total, "detail": r.detail} for r in results
        ],
        "ready_rebuilt": rebuilt,
    }
    # Se nenhum dia foi gravado, o log da Vercel mostra o disparo como falha.
    return JSONResponse(body, status_code=200 if any(r.status == "saved" for r in results) else 502)


@asynccontextmanager
async def open_forecast() -> AsyncIterator[tuple]:
    """O banco e o modelo da previsão. Importados só aqui: o resto do site não carrega nada disso."""
    from .forecast_db import PostgresForecastStore
    from .forecast_model import load_model

    async with connect() as conn:
        yield PostgresForecastStore(conn), load_model()


def _peak_memory_mb() -> int:
    """O máximo de memória deste processo até agora, para comparar com o limite da Vercel."""
    import resource
    import sys

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(peak / (1024 * 1024 if sys.platform == "darwin" else 1024))


@app.get("/api/cron/forecast")
async def cron_forecast(authorization: str | None = Header(default=None)) -> JSONResponse:
    """Grava a previsão do dia UTC que acabou de começar e as dos três seguintes. Mesma proteção da coleta diária."""
    if not os.environ.get("CRON_SECRET"):
        raise HTTPException(status_code=503, detail="CRON_SECRET não configurado")
    if not _cron_authorized(authorization):
        raise HTTPException(status_code=401, detail="não autorizado")
    from .forecast import run_forecast
    from .forecast_model import LEADS, load_model, path_for

    try:
        async with open_forecast() as (store, model):
            report = await run_forecast(
                store, model, today_utc(), ahead=lambda: {lead: load_model(path_for(lead)) for lead in LEADS if lead > 1}
            )
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"banco indisponível: {exc}") from exc
    except Exception as exc:  # noqa: BLE001 - tabela ausente, dado estragado: 503, sem detalhe
        logger.warning("previsão: %s", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail=f"previsão não gravada: {exc.__class__.__name__}") from exc
    if report.status == "failed" or report.problems:
        logger.warning("previsão de %s: %s (%s) %s", report.day, report.status, report.detail, report.problems)
    body = {**vars(report), "day": report.day.isoformat(), "ahead": [day.isoformat() for day in report.ahead], "memory_mb": _peak_memory_mb()}
    return JSONResponse(body, status_code=502 if report.status == "failed" else 200)


@app.get("/api/config")
async def config() -> JSONResponse:
    """Token público do Mapbox, que o navegador precisa ver. ``null`` se não houver."""
    token = os.environ.get("MAPBOX_TOKEN", "").strip()
    if token and not token.startswith("pk."):
        # Um token secreto (sk.) colado por engano nunca pode chegar ao navegador.
        logger.warning("MAPBOX_TOKEN não é um token público (pk.); ignorado")
        token = ""
    return JSONResponse({"mapboxToken": token or None}, headers={"Cache-Control": "no-store"})


@app.get("/", response_model=None)
async def root(request: Request) -> RedirectResponse | dict:
    # Decisão do autor (DEC-025, DEC-046): quem decide é o endereço, nunca o idioma do navegador.
    if WEB_DIST.is_dir():
        return RedirectResponse(f"/{host_language(request.headers) or 'en'}/")
    return {"app": "Fogo-em-Foco API", "docs": "/docs", "build": "web/dist ausente"}


def _site_address(request: Request) -> str:
    """https://endereço/idioma/ do site público. Os outros endereços ficam fora dos buscadores."""
    language = host_language(request.headers)
    if language is None:
        raise HTTPException(status_code=404)
    return f"https://{SITE_HOSTS[language]}/{language}/"


@app.api_route("/robots.txt", methods=["GET", "HEAD"])
async def robots(request: Request) -> Response:
    # /api fica liberado: sem os dados, o buscador veria a página vazia.
    site = _site_address(request).rsplit("/", 2)[0]
    return Response(f"User-agent: *\nAllow: /\n\nSitemap: {site}/sitemap.xml\n", media_type="text/plain")


@app.api_route("/sitemap.xml", methods=["GET", "HEAD"])
async def sitemap(request: Request) -> Response:
    # Só a página inicial: os dias apontam para ela como oficial (canonical).
    return Response(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url><loc>{_site_address(request)}</loc></url>\n"
        "</urlset>\n",
        media_type="application/xml",
    )


class SiteFiles(StaticFiles):
    """O site: uma página por idioma, também nos endereços com data.

    Páginas HTML sempre vão inteiras; o resto segue o padrão do Starlette.

    O ETag do Starlette vem só da data e do tamanho do arquivo. Na Vercel a data é a mesma em todo
    deploy, e o HTML de duas versões costuma ter o mesmo tamanho: o navegador recebia 304 e ficava
    com a página antiga, que aponta para arquivos que não existem mais.
    """

    async def get_response(self, path: str, scope: Scope) -> Response:
        language = host_language(Headers(scope=scope))
        if SHARED_DAY.fullmatch(path):
            return RedirectResponse(f"/{language or 'en'}/{path}")
        # O endereço manda: /en no endereço em português abre o mesmo dia em português, e o contrário.
        page = LANGUAGE_PAGE.fullmatch(path)
        if page and language and page[1] != language:
            return RedirectResponse(f"/{language}{page[2] or '/'}")
        return await super().get_response(path, scope)

    def lookup_path(self, path: str) -> tuple[str, os.stat_result | None]:
        # A mesma página serve qualquer dia: quem lê a data na URL é a tela.
        if DAY_PAGE.fullmatch(path):
            path = f"{path[:2]}/index.html"
        return super().lookup_path(path)

    def file_response(
        self, full_path: PathLike, stat_result: os.stat_result, scope: Scope, status_code: int = 200
    ) -> Response:
        if not str(full_path).endswith(".html"):
            return super().file_response(full_path, stat_result, scope, status_code)
        # Resposta simples, sem ETag nem Last-Modified: nenhum cache no caminho pode comparar por eles.
        return HTMLResponse(
            Path(full_path).read_bytes(), status_code=status_code, headers={"Cache-Control": "no-cache"}
        )


if WEB_DIST.is_dir():
    app.mount("/", SiteFiles(directory=WEB_DIST, html=True), name="web")
