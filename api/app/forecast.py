"""Previsão diária de detecções (V4): junta detecções e clima, roda o modelo e guarda o resultado.

Roda logo depois que o dia UTC ``D`` fecha e prevê ``D+1``, que é o dia que acaba de começar. Sem um
dado necessário, não há previsão: nada é inventado, e a de ontem nunca passa por hoje.

Com os mesmos dados, prevê também os três dias seguintes a ``D+1``, cada um com o próprio modelo e o
tempo previsto para ele na mesma rodada (DEC-045).
"""
from __future__ import annotations

import asyncio
import gzip
import logging
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from statistics import median
from typing import Protocol

import httpx
import numpy as np

from .config import CRON_LOOKBACK_DAYS, GFS_MAX_BYTES, GFS_TIMEOUT_SECONDS, GFS_URL, SATELLITES
from .daily import looks_incomplete
from .firms import Detection, FirmsError, fetch_sources
from .forecast_inputs import CAP, CLOUDY, DAILY, Hexes, Weather, build, hex_of, inputs, inputs_ahead
from .forecast_model import Model
from .forecast_weather import RUN_HOUR, WeatherError, ranges, steps, weather_of
from .gfs import GribError

logger = logging.getLogger(__name__)

WINDOW = CAP + 1  # dias de detecções e de chuva que o modelo olha
AIR_DAYS = 8  # os outros campos do clima: amanhã e a semana anterior
AIR = tuple(name for name in DAILY + CLOUDY if name != "rain")
MAX_RECOVERED_DAYS = 4  # por execução, além dos dias recentes
# Depois disto não começa outra busca: com todos os prazos no limite, a previsão de hoje ainda cabe nos
# 300 s da função. Os próximos dias só começam se ainda houver folga para eles.
BUDGET_SECONDS = 95.0
AHEAD_LATEST_SECONDS = 170.0
# Um dia recente só vale se parecer inteiro. Em 300 dias completos de satélite, a última detecção veio
# depois das 22:00 UTC em 299. Metade do normal é o mesmo limite de dia incompleto usado no treino.
LAST_HOUR = 22
INCOMPLETE_BELOW = 0.5
NORMAL_DAYS = 14  # o normal é o das duas semanas anteriores: ele muda com a estação do ano
WEATHER_DEADLINE_SECONDS = 60.0
WEATHER_THREADS = 8
LOW_BITS = (1 << 33) - 1  # os dígitos que a resolução 4 não usa são todos 1


class ForecastError(RuntimeError):
    """Não dá para prever hoje. A mensagem diz o que falta."""


# --- o que vai para o banco -------------------------------------------------


@dataclass(frozen=True)
class DayCells:
    """As detecções de um dia, somadas por hexágono, com os dois satélites juntos."""

    cells: np.ndarray
    counts: np.ndarray
    power: np.ndarray
    by_satellite: dict[str, int] = field(default_factory=dict)

    @classmethod
    def of(cls, detections: list[Detection]) -> DayCells:
        found: dict[int, tuple[int, float]] = {}
        for one in detections:
            cell = hex_of(one.latitude, one.longitude)
            count, power = found.get(cell, (0, 0.0))
            found[cell] = (count + 1, max(power, one.frp))
        cells = sorted(found)
        return cls(
            np.array(cells, np.int64),
            np.array([found[cell][0] for cell in cells], np.int32),
            np.array([found[cell][1] for cell in cells], np.float32),
            {satellite: 0 for satellite in SATELLITES} | Counter(one.satellite for one in detections),
        )

    def amounts(self) -> bytes:
        return _pack(self.counts.astype("<i4").tobytes() + self.power.astype("<f4").tobytes())


def pack_cells(cells: np.ndarray) -> bytes:
    if len(cells) and ((cells & LOW_BITS) != LOW_BITS).any():
        raise ValueError("hexágono de outra resolução")
    return _pack(np.diff(cells >> 33, prepend=0).astype("<u4").tobytes())


def unpack_cells(data: bytes) -> np.ndarray:
    return (np.cumsum(np.frombuffer(gzip.decompress(data), "<u4"), dtype=np.int64) << 33) | LOW_BITS


def unpack_day(cells: bytes, amounts: bytes) -> DayCells:
    found, raw = unpack_cells(cells), gzip.decompress(amounts)
    if len(raw) != 8 * len(found):
        raise ValueError("dia guardado com tamanho inesperado")
    return DayCells(found, np.frombuffer(raw, "<i4", len(found)), np.frombuffer(raw, "<f4", offset=4 * len(found)))


def pack_weather(values: np.ndarray) -> bytes:
    """Centésimos inteiros: o clima já vem com 2 casas (``weather_of``)."""
    return _pack(np.round(values.astype(np.float64) * 100).astype("<i4").tobytes())


def unpack_weather(data: bytes, cells: int) -> np.ndarray:
    return (np.frombuffer(gzip.decompress(data), "<i4").reshape(-1, cells) / 100).astype(np.float32)


def pack_probability(values: np.ndarray) -> bytes:
    if not ((values >= 0) & (values <= 1)).all():
        raise ValueError("probabilidade fora de 0 a 1")
    return _pack(np.round(values * 10_000).astype("<u2").tobytes())


def unpack_probability(data: bytes) -> np.ndarray:
    return np.frombuffer(gzip.decompress(data), "<u2") / 10_000


def _pack(data: bytes) -> bytes:
    return gzip.compress(data, 6, mtime=0)


# --- o banco, visto daqui ---------------------------------------------------


@dataclass(frozen=True)
class Stored:
    """O que já existe de um dia, sem os dados."""

    by_satellite: dict[str, int] | None  # ``None``: as detecções ainda não vieram
    weather: bool
    air: bool


@dataclass
class History:
    days: dict[date, DayCells] = field(default_factory=dict)
    older: dict[date, np.ndarray] = field(default_factory=dict)  # antes da janela, só os hexágonos
    rain: dict[date, np.ndarray] = field(default_factory=dict)
    air: dict[date, np.ndarray] = field(default_factory=dict)


class ForecastStore(Protocol):
    async def has_forecast(self, day: date) -> bool: ...
    async def stored_days(self, first: date, last: date, version: str) -> dict[date, Stored]: ...
    async def save_detections(self, day: date, found: DayCells, fetched_at: datetime) -> None: ...
    async def save_weather(self, day: date, rain: bytes, air: bytes | None, version: str) -> None: ...
    async def history(self, first: date, window: date, air: date, last: date, cells: int) -> History: ...
    async def save_forecast(self, day: date, version: str, run: datetime, probability: bytes) -> bool: ...
    async def leads_stored(self, last: date) -> set[int]: ...
    async def save_ahead(self, day: date, lead: int, version: str, run: datetime, probability: bytes) -> bool: ...
    async def purge_weather(self, rain_before: date, air_before: date) -> None: ...


# --- buscar o que falta -----------------------------------------------------


async def collect_detections(day: date, today: date) -> DayCells:
    """Num dia recente, um satélite sem dados do fim do dia é dado que ainda não chegou: erro.

    Num dia mais antigo é uma pane, e vale o que existe, mesmo zero: o treino também contou assim."""
    sources = await fetch_sources(day=day)
    detections = [one for source in sources for one in source.detections]
    if any(one.acquired_at.date() != day for one in detections):
        raise FirmsError("a FIRMS devolveu detecções de outro dia")
    if (today - day).days <= CRON_LOOKBACK_DAYS:
        for satellite in SATELLITES:
            if not any(one.satellite == satellite and one.acquired_at.hour >= LAST_HOUR for one in detections):
                raise FirmsError(f"o fim do dia ainda não chegou ({satellite})")
    return await asyncio.to_thread(DayCells.of, detections)


async def fetch_weather(run: date, model_points: tuple[np.ndarray, np.ndarray], lead: int = 1) -> np.ndarray:
    """[campo, hexágono] da rodada das 18:00 UTC de ``run``, para ``lead`` dias depois."""
    slots = asyncio.Semaphore(WEATHER_THREADS)

    async def get(client: httpx.AsyncClient, url: str, span: tuple[int, int] | None = None) -> bytes:
        headers = {"Range": f"bytes={span[0]}-{span[1]}"} if span else {}
        async with slots, client.stream("GET", url, headers=headers) as response:
            # Sem o 206, viria o arquivo inteiro: nem começa a ler.
            if response.status_code != (206 if span else 200):
                raise WeatherError(f"NOAA respondeu {response.status_code}")
            body = bytearray()
            async for chunk in response.aiter_bytes():
                body += chunk
                if len(body) > GFS_MAX_BYTES:
                    raise WeatherError("NOAA: resposta grande demais")
        if span and len(body) != span[1] - span[0] + 1:
            raise WeatherError("NOAA: resposta incompleta")
        return bytes(body)

    async def step(client: httpx.AsyncClient, ahead: int) -> list[bytes]:
        url = f"{GFS_URL}/gfs.{run:%Y%m%d}/{RUN_HOUR}/atmos/gfs.t{RUN_HOUR}z.pgrb2.0p50.f{ahead:03}"
        index = (await get(client, f"{url}.idx")).decode("ascii", "replace")
        return await asyncio.gather(*(get(client, url, span) for span in ranges(index, ahead)))

    try:
        async with asyncio.timeout(WEATHER_DEADLINE_SECONDS):
            async with httpx.AsyncClient(timeout=GFS_TIMEOUT_SECONDS, follow_redirects=False) as client:
                parts = await asyncio.gather(*(step(client, ahead) for ahead in steps(lead)))
        data = b"".join(message for messages in parts for message in messages)
        return await asyncio.to_thread(weather_of, data, run, *model_points, lead)
    except TimeoutError:
        raise WeatherError("NOAA: prazo esgotado") from None
    except httpx.HTTPError as exc:
        raise WeatherError(f"NOAA: {exc.__class__.__name__}") from None
    except (GribError, ValueError) as exc:
        raise WeatherError(f"NOAA: arquivo inesperado ({exc})") from exc


# --- a conta ----------------------------------------------------------------


def predict(model: Model, last: date, history: History) -> np.ndarray:
    """Probabilidade de haver detecção em cada hexágono no dia seguinte a ``last``."""
    return model.probability(inputs(*known_until(model, last, history), WINDOW - 1))


def predict_ahead(model: Model, known: tuple[Hexes, Weather], target: np.ndarray) -> np.ndarray:
    """O mesmo para um dia mais longe. ``target``: o tempo previsto para ele, na ordem de ``DAILY + CLOUDY``."""
    if not np.array_equal(model.cells, known[0].cells):
        raise ValueError("os modelos têm hexágonos diferentes")
    return model.probability(inputs_ahead(*known, WINDOW - 1, dict(zip(DAILY + CLOUDY, target))))


def known_until(model: Model, last: date, history: History) -> tuple[Hexes, Weather]:
    """As detecções e o clima dos 61 dias até ``last``, nas tabelas que o modelo lê."""
    if last < model.last_day:
        raise ForecastError("o modelo já conhece dias depois deste")
    first = last - timedelta(days=WINDOW - 1)
    window = [first + timedelta(days=n) for n in range(WINDOW)]
    known = [history.days[day] for day in window]
    grid = build(
        first,
        WINDOW,
        np.repeat(np.arange(WINDOW), [len(day.cells) for day in known]),
        np.concatenate([day.cells for day in known]),
        np.concatenate([day.counts for day in known]),
        np.concatenate([day.power for day in known]),
        model.cells,
    )
    # Dias ativos antes da janela: os que o modelo trouxe do treino, menos os que a janela já conta,
    # mais os que passaram entre o fim do treino e o começo da janela.
    inside = sum(day <= model.last_day for day in window)
    earlier = model.active_days.astype(np.int64) - grid.active[:inside].sum(axis=0, dtype=np.int64)
    for day, cells in history.older.items():
        if model.last_day < day < first:
            earlier += np.isin(model.cells, cells)
    grid.earlier = np.maximum(earlier, 0)
    grid.earlier_days = (first - model.first_day).days

    values = {name: np.full((WINDOW, len(model.cells)), np.nan, np.float32) for name in DAILY + CLOUDY}
    for n, day in enumerate(window):
        values["rain"][n] = history.rain[day]
        if day in history.air:
            for name, row in zip(AIR, history.air[day]):
                values[name][n] = row
    # Se faltar um campo que o modelo usa, o NaN chega à nota, que recusa.
    return grid, Weather(first, values)


@dataclass
class Report:
    day: date  # o dia previsto
    status: str  # "saved", "exists" ou "failed"
    detail: str | None = None
    hexagons: int | None = None
    ahead: list[date] = field(default_factory=list)  # os próximos dias gravados agora
    problems: list[str] = field(default_factory=list)
    seconds: dict[str, float] = field(default_factory=dict)


async def run_forecast(
    store: ForecastStore,
    model: Model,
    today: date,
    *,
    ahead: Callable[[], dict[int, Model]] = dict,
    recover: int = MAX_RECOVERED_DAYS,
    budget: float = BUDGET_SECONDS,
) -> Report:
    """Completa o que falta no banco e grava a previsão de ``today`` e as dos próximos dias.

    ``ahead`` carrega o modelo de cada distância, contada do último dia completo (2 é amanhã). Nada do que
    acontece com eles pode impedir a de hoje, que é sempre gravada antes."""
    report, last = Report(today, "failed"), today - timedelta(days=1)
    pending: dict[int, Model] | None = None
    if await store.has_forecast(today) and not (pending := await not_stored(store, ahead, last, report)):
        report.status = "exists"
        return report
    started = time.monotonic()
    await fill(store, model, today, report, recover=recover, budget=budget)
    report.seconds["fetch"] = round(time.monotonic() - started, 1)

    first = min(last - timedelta(days=WINDOW - 1), model.last_day + timedelta(days=1))
    missing = what_is_missing(await store.stored_days(first, last, model.version), model, last)
    if missing:
        report.detail = "falta: " + ", ".join(missing[:6]) + (f" e mais {len(missing) - 6}" if len(missing) > 6 else "")
        return report
    began = time.monotonic()
    window, air = last - timedelta(days=WINDOW - 1), last - timedelta(days=AIR_DAYS - 1)
    history = await store.history(first, window, air, last, len(model.cells))
    report.seconds["read"] = round(time.monotonic() - began, 1)
    began = time.monotonic()
    known = await asyncio.to_thread(known_until, model, last, history)
    probability = await asyncio.to_thread(lambda: model.probability(inputs(*known, WINDOW - 1)))
    report.seconds["predict"] = round(time.monotonic() - began, 1)
    run = datetime(last.year, last.month, last.day, RUN_HOUR, tzinfo=timezone.utc)
    saved = await store.save_forecast(today, model.version, run, pack_probability(probability))
    report.status, report.hexagons = "saved" if saved else "exists", len(probability)
    if pending is None:
        pending = await not_stored(store, ahead, last, report)
    if pending and time.monotonic() - started > AHEAD_LATEST_SECONDS:
        report.problems.append("sem tempo para os próximos dias nesta execução")
    elif pending:
        began = time.monotonic()
        await save_ahead(store, pending, last, run, known, report)
        report.seconds["ahead"] = round(time.monotonic() - began, 1)
    try:
        await store.purge_weather(window, air)
    except Exception as exc:  # noqa: BLE001 - a previsão já está gravada; a limpeza fica para amanhã
        logger.warning("limpeza do clima: %s", exc.__class__.__name__)
    return report


async def not_stored(store: ForecastStore, ahead: Callable[[], dict[int, Model]], last: date, report: Report) -> dict[int, Model]:
    """Os modelos dos próximos dias que ainda não têm previsão com dados até ``last``."""
    try:
        models = ahead()
        stored = await store.leads_stored(last) if models else set()
        return {lead: model for lead, model in models.items() if lead not in stored}
    except Exception as exc:  # noqa: BLE001 - arquivo ou tabela com problema: vale só a previsão de hoje
        report.problems.append(f"próximos dias: {exc.__class__.__name__}")
        return {}


async def save_ahead(
    store: ForecastStore, models: dict[int, Model], last: date, run: datetime, known: tuple[Hexes, Weather], report: Report
) -> None:
    """Os próximos dias. O que dá errado em um não impede os outros, nem mexe na previsão de hoje."""
    points = known[0].latitude, known[0].longitude
    found = await asyncio.gather(*(fetch_weather(last, points, lead) for lead in models), return_exceptions=True)
    for (lead, model), target in zip(models.items(), found):
        day = last + timedelta(days=lead)
        try:
            if isinstance(target, BaseException):
                raise target
            probability = await asyncio.to_thread(predict_ahead, model, known, target)
            if await store.save_ahead(day, lead, model.version, run, pack_probability(probability)):
                report.ahead.append(day)
        except WeatherError as exc:
            report.problems.append(f"previsão de {day}: {exc}")
        except Exception as exc:  # noqa: BLE001 - só a classe: a mensagem pode ter detalhes do banco
            report.problems.append(f"previsão de {day}: {exc.__class__.__name__}")


def needed(model: Model, last: date) -> tuple[list[date], list[date], list[date]]:
    """Dias de detecções, de chuva e dos outros campos sem os quais não há previsão."""
    window = [last - timedelta(days=n) for n in range(WINDOW)]
    after_training = [last - timedelta(days=n) for n in range((last - model.last_day).days)]
    return sorted({*window, *after_training}, reverse=True), window, window[:AIR_DAYS]


NOTHING = Stored(None, False, False)


def what_is_missing(stored: dict[date, Stored], model: Model, last: date) -> list[str]:
    detections, rain, air = needed(model, last)
    before = [stored.get(last - timedelta(days=n), NOTHING).by_satellite for n in range(1, NORMAL_DAYS + 1)]
    known = [counts for counts in before if counts is not None]
    typical = {name: median(one.get(name, 0) for one in known) for name in SATELLITES} if known else {}
    newest = stored.get(last, NOTHING).by_satellite or {}
    return [
        *(f"detecções de {day}" for day in detections if stored.get(day, NOTHING).by_satellite is None),
        *(
            f"parte das detecções de {last} ({name})"
            for name, normal in typical.items()
            if newest and newest.get(name, 0) < normal * INCOMPLETE_BELOW
        ),
        *(f"clima de {day}" for day in rain if _lacks_weather(stored, day, air)),
    ]


def _lacks_weather(stored: dict[date, Stored], day: date, air: list[date]) -> bool:
    have = stored.get(day, NOTHING)
    return not have.weather or (day in air and not have.air)


async def fill(store: ForecastStore, model: Model, today: date, report: Report, *, recover: int, budget: float) -> None:
    """Primeiro ontem, depois os buracos, e no fim os dias recentes de novo, porque chegam dados atrasados.

    Uma busca que falha vira aviso; quem decide se dá para prever é ``what_is_missing``."""
    started, last = time.monotonic(), today - timedelta(days=1)
    detections, rain, air = needed(model, last)
    stored = await store.stored_days(detections[-1], last, model.version)
    points = await asyncio.to_thread(centres, model)
    recent = detections[:CRON_LOOKBACK_DAYS]

    async def collect(day: date) -> None:
        found = await collect_detections(day, today)
        before = stored.get(day, NOTHING).by_satellite
        if before and looks_incomplete(found.by_satellite, before):
            report.problems.append(f"{day}: bem menor que o guardado; mantido o anterior")
        else:
            await store.save_detections(day, found, datetime.now(timezone.utc))
            silent = [name for name in SATELLITES if not found.by_satellite.get(name)]
            if silent:
                report.problems.append(f"{day}: sem detecções de {' e '.join(silent)}; guardado como zero")

    async def weather(run: date) -> None:
        values = dict(zip(DAILY + CLOUDY, await fetch_weather(run, points)))
        others = pack_weather(np.stack([values[name] for name in AIR])) if run in air else None
        await store.save_weather(run, pack_weather(values["rain"]), others, model.version)

    def gaps(missing: list[date]) -> list[date]:
        """O ponto de partida gira a cada dia: um dia que nunca dá certo não trava os outros."""
        older = [day for day in missing if day not in recent]
        start = today.toordinal() * recover % len(older) if len(older) > recover else 0
        return [day for day in missing if day in recent and day != last] + (older[start:] + older[:start])[:recover]

    no_detections = gaps([day for day in detections if stored.get(day, NOTHING).by_satellite is None])
    no_weather = [day for day in rain if _lacks_weather(stored, day, air)]
    steps = [
        (collect, last),
        *((weather, day) for day in no_weather if day == last),
        *((collect, day) for day in no_detections),
        *((weather, day) for day in gaps(no_weather)),
        *((collect, day) for day in recent if day != last and day not in no_detections),
    ]
    for work, day in steps:
        if time.monotonic() - started > budget:
            report.problems.append("sem tempo para buscar tudo nesta execução")
            return
        try:
            await work(day)
        except FirmsError as exc:
            report.problems.append(f"{day}: {exc}")
        except WeatherError as exc:
            report.problems.append(f"clima de {day}: {exc}")


def centres(model: Model) -> tuple[np.ndarray, np.ndarray]:
    import h3.api.basic_int as h3

    found = np.array([h3.cell_to_latlng(int(cell)) for cell in model.cells], np.float64)
    return found[:, 0], found[:, 1]
