"""A previsão diária: sem rede e sem banco. O modelo é o de verdade, com poucos hexágonos."""
from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app import forecast
from app.firms import Detection, FirmsError, SourceCsv
from app.forecast import AIR, WINDOW, DayCells, History, Stored, predict, run_forecast
from app.forecast_inputs import CLOUDY, DAILY, Weather, build, dry_air, inputs
from app.forecast_model import load_model, path_for
from app.forecast_weather import FIELDS, WeatherError, steps

TODAY = date(2026, 12, 31)
LAST = TODAY - timedelta(days=1)
FULL = load_model()
# Os primeiros hexágonos bastam, e os testes ficam rápidos.
MODEL = replace(FULL, cells=FULL.cells[:300], active_days=FULL.active_days[:300])


# Os dos próximos dias, com os mesmos hexágonos.
AHEAD = {lead: replace(load_model(path_for(lead)), cells=MODEL.cells, active_days=MODEL.active_days) for lead in (2, 3, 4)}


def day_cells(day: date) -> DayCells:
    rng = np.random.default_rng(day.toordinal())
    cells = MODEL.cells[rng.random(300) < 0.3]
    return DayCells(cells, rng.integers(1, 40, len(cells)).astype(np.int32), (rng.random(len(cells)) * 90).astype(np.float32), {"N20": 500, "N21": 500})


def weather_of_day(day: date, lead: int = 1) -> np.ndarray:
    rng = np.random.default_rng(day.toordinal() + 1 + 10**6 * (lead - 1))
    return np.round(rng.random((7, 300)) * 40, 2).astype(np.float32)


class Memory:
    """``ForecastStore`` em memória, guardando os mesmos bytes que iriam para o banco."""

    def __init__(self) -> None:
        self.cells: dict[date, tuple] = {}
        self.rain: dict[date, bytes] = {}
        self.air: dict[date, bytes] = {}
        self.forecasts: dict[date, tuple] = {}
        self.ahead: dict[tuple[date, int], tuple] = {}
        self.purged: tuple | None = None

    async def has_forecast(self, day):
        return day in self.forecasts

    async def stored_days(self, first, last, version):
        assert version == MODEL.version
        days = {day for day in {*self.cells, *self.rain} if first <= day <= last}
        return {day: Stored(self.cells[day][2] if day in self.cells else None, day in self.rain, day in self.air) for day in days}

    async def save_detections(self, day, found, fetched_at):
        self.cells[day] = forecast.pack_cells(found.cells), found.amounts(), found.by_satellite

    async def save_weather(self, day, rain, air, version):
        self.rain[day] = rain
        if air is not None:
            self.air[day] = air

    async def history(self, first, window, air, last, cells):
        found = History()
        for day, (ids, amounts, _) in self.cells.items():
            if window <= day <= last:
                found.days[day] = forecast.unpack_day(ids, amounts)
            elif first <= day < window:
                found.older[day] = forecast.unpack_cells(ids)
        found.rain = {day: forecast.unpack_weather(data, cells)[0] for day, data in self.rain.items() if window <= day <= last}
        found.air = {day: forecast.unpack_weather(data, cells) for day, data in self.air.items() if air <= day <= last}
        return found

    async def save_forecast(self, day, version, run, probability):
        if day in self.forecasts:
            return False
        self.forecasts[day] = version, run, probability
        return True

    async def leads_stored(self, last):
        return {lead for day, lead in self.ahead if day - timedelta(days=lead) == last}

    async def save_ahead(self, day, lead, version, run, probability):
        return self.ahead.setdefault((day, lead), new := (version, run, probability)) is new

    async def purge_weather(self, rain_before, air_before):
        self.purged = rain_before, air_before


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[date]]:
    seen: dict[str, list[date]] = {"detections": [], "weather": []}

    async def detections(day, today):
        assert today == TODAY
        seen["detections"].append(day)
        return day_cells(day)

    async def weather(run, points, lead=1):
        assert len(points[0]) == 300
        seen["weather"].append(run)
        return weather_of_day(run, lead)

    monkeypatch.setattr(forecast, "collect_detections", detections)
    monkeypatch.setattr(forecast, "fetch_weather", weather)
    return seen


def full_store(skip: tuple[date, ...] = ()) -> Memory:
    store = Memory()

    async def seed() -> None:
        for n in range(WINDOW):
            day = LAST - timedelta(days=n)
            if day not in skip:
                found, values = day_cells(day), dict(zip(DAILY + CLOUDY, weather_of_day(day)))
                await store.save_detections(day, found, datetime.now(timezone.utc))
                await store.save_weather(day, forecast.pack_weather(values["rain"]), forecast.pack_weather(np.stack([values[name] for name in AIR])), "")

    asyncio.run(seed())
    return store


def go(store: Memory, **options):
    return asyncio.run(run_forecast(store, MODEL, TODAY, **options))


def test_the_forecast_equals_the_one_made_from_the_whole_history(asked) -> None:
    """Desde o primeiro dia conhecido até hoje, como no treino, contra os 61 dias guardados."""
    days = [MODEL.first_day + timedelta(days=n) for n in range((LAST - MODEL.first_day).days + 1)]
    known = [day_cells(day) for day in days]
    grid = build(
        days[0], len(days), np.repeat(np.arange(len(days)), [len(one.cells) for one in known]),
        *(np.concatenate([getattr(one, name) for one in known]) for name in ("cells", "counts", "power")), MODEL.cells,
    )  # fmt: skip
    values = np.stack([weather_of_day(day) for day in days], axis=1)
    whole = inputs(grid, Weather(days[0], dict(zip(DAILY + CLOUDY, values))), len(days) - 1)
    trained = (MODEL.last_day - MODEL.first_day).days + 1
    model = replace(MODEL, active_days=grid.active[:trained].sum(axis=0, dtype=np.uint16))
    store = full_store()
    report = asyncio.run(run_forecast(store, model, TODAY))
    assert (report.status, report.hexagons, report.problems) == ("saved", 300, [])
    version, run, packed = store.forecasts[TODAY]
    assert (version, run) == ("2026-12-20", datetime(2026, 12, 30, 18, tzinfo=timezone.utc))
    assert forecast.unpack_probability(packed) == pytest.approx(model.probability(whole), abs=5.1e-5)


def test_the_next_days_use_their_own_model_and_weather(asked) -> None:
    store = full_store()
    report = go(store, ahead=lambda: AHEAD)
    assert report.ahead == [TODAY + timedelta(days=n) for n in (1, 2, 3)] and report.status == "saved" and not report.problems
    history = asyncio.run(store.history(LAST - timedelta(days=WINDOW - 1), LAST - timedelta(days=WINDOW - 1), LAST - timedelta(days=7), LAST, 300))
    known = forecast.known_until(MODEL, LAST, history)
    for lead, model in AHEAD.items():
        # O tempo do dia previsto entra no lugar do de hoje; o resto das entradas é o mesmo.
        x, target = inputs(*known, WINDOW - 1), dict(zip(DAILY + CLOUDY, weather_of_day(LAST, lead)))
        for name, field in {"temperature_next": "temperature", "rain_next": "rain", "cloud_next_min": "cloud_min"}.items():
            x[:, forecast_names().index(name)] = target[field]
        for name, field in {"humidity_next": "humidity", "wind_next": "wind", "cloud_next": "cloud_mean", "cloud_next_max": "cloud_max"}.items():
            x[:, forecast_names().index(name)] = target[field]
        x[:, forecast_names().index("dry_air_next")] = dry_air(target["temperature"], target["humidity"])
        version, run, packed = store.ahead[LAST + timedelta(days=lead), lead]
        assert (version, run) == (f"2026-12-20+{lead}", datetime(2026, 12, 30, 18, tzinfo=timezone.utc))
        assert forecast.unpack_probability(packed) == pytest.approx(model.probability(x), abs=5.1e-5)
    # De novo no mesmo dia: nada muda e nada é buscado.
    before = len(asked["weather"])
    assert go(store, ahead=lambda: AHEAD).status == "exists" and len(asked["weather"]) == before


def test_one_missing_day_ahead_stops_neither_today_nor_the_others(asked, monkeypatch: pytest.MonkeyPatch) -> None:
    async def partly(run, points, lead=1):
        if lead == 3:
            raise WeatherError("NOAA respondeu 404")
        return weather_of_day(run, lead)

    working = forecast.fetch_weather
    monkeypatch.setattr(forecast, "fetch_weather", partly)
    store = full_store()
    report = go(store, ahead=lambda: AHEAD)
    assert report.status == "saved" and TODAY in store.forecasts and {lead for _, lead in store.ahead} == {2, 4}
    assert report.problems == [f"previsão de {TODAY + timedelta(days=2)}: NOAA respondeu 404"]
    # Na próxima execução do mesmo dia, só a que faltou.
    monkeypatch.setattr(forecast, "fetch_weather", working)
    kept = store.forecasts[TODAY]
    report = go(store, ahead=lambda: AHEAD)
    assert (report.status, report.ahead, store.forecasts[TODAY]) == ("exists", [TODAY + timedelta(days=2)], kept)


def test_no_trouble_with_the_next_days_costs_the_forecast_of_today(asked, monkeypatch: pytest.MonkeyPatch) -> None:
    def no_file():
        raise FileNotFoundError("forecast-model-3.npz")

    async def no_table(last):
        raise RuntimeError("detalhe do banco")

    store = full_store()
    report = go(store, ahead=no_file)
    assert (report.status, report.problems) == ("saved", ["próximos dias: FileNotFoundError"]) and TODAY in store.forecasts
    store = full_store()
    store.leads_stored = no_table
    report = go(store, ahead=lambda: AHEAD)
    assert (report.status, report.problems) == ("saved", ["próximos dias: RuntimeError"]) and TODAY in store.forecasts

    # Um modelo com outros hexágonos: só o dia dele fica sem previsão, e a limpeza do clima acontece.
    other = {**AHEAD, 3: replace(AHEAD[3], cells=MODEL.cells[::-1])}
    store = full_store()
    report = go(store, ahead=lambda: other)
    assert report.problems == [f"previsão de {TODAY + timedelta(days=2)}: ValueError"] and {lead for _, lead in store.ahead} == {2, 4}
    assert store.purged is not None

    monkeypatch.setattr(forecast, "AHEAD_LATEST_SECONDS", -1)
    store = full_store()
    report = go(store, ahead=lambda: AHEAD)
    assert report.status == "saved" and report.problems == ["sem tempo para os próximos dias nesta execução"] and not store.ahead


def test_days_between_the_training_and_the_window_count_as_history() -> None:
    last = MODEL.last_day + timedelta(days=WINDOW + 2)  # a janela já começou depois do treino
    window = [last - timedelta(days=n) for n in range(WINDOW)]
    values = {day: dict(zip(DAILY + CLOUDY, weather_of_day(day))) for day in window}
    history = History(
        days={day: day_cells(day) for day in window},
        older={MODEL.last_day + timedelta(days=n): day_cells(MODEL.last_day + timedelta(days=n)).cells for n in (1, 2)},
        rain={day: values[day]["rain"] for day in window},
        air={day: np.stack([values[day][name] for name in AIR]) for day in window[:8]},
    )
    seen = {}

    class Spy:
        cells, active_days, first_day, last_day = MODEL.cells, MODEL.active_days, MODEL.first_day, MODEL.last_day

        def probability(self, x):
            seen["often_always"] = x[:, forecast_names().index("often_always")]
            return MODEL.probability(x)

    predict(Spy(), last, history)
    active = MODEL.active_days + sum(np.isin(MODEL.cells, day_cells(MODEL.last_day + timedelta(days=n)).cells).astype(int) for n in range(1, WINDOW + 3))
    assert seen["often_always"] == pytest.approx(active / ((last - MODEL.first_day).days + 1), rel=1e-6)


def test_a_day_the_model_already_knows_is_refused() -> None:
    with pytest.raises(forecast.ForecastError, match="já conhece"):
        predict(MODEL, MODEL.last_day - timedelta(days=1), History())


def forecast_names() -> list[str]:
    from app.forecast_inputs import NAMES

    return NAMES


def test_a_normal_day_asks_only_for_what_is_new(asked) -> None:
    store = full_store(skip=(LAST,))
    assert go(store).status == "saved"
    assert asked == {"detections": [LAST - timedelta(days=n) for n in range(3)], "weather": [LAST]}
    assert store.purged == (LAST - timedelta(days=60), LAST - timedelta(days=7))
    # De novo no mesmo dia: a previsão gravada não muda e nada é buscado.
    before = dict(store.forecasts)
    assert go(store).status == "exists" and store.forecasts == before and len(asked["weather"]) == 1


def test_without_a_needed_day_there_is_no_forecast(asked, monkeypatch: pytest.MonkeyPatch) -> None:
    async def fails(run, points):
        raise WeatherError("NOAA respondeu 404")

    monkeypatch.setattr(forecast, "fetch_weather", fails)
    store = full_store(skip=(LAST,))
    report = go(store)
    assert report.status == "failed" and report.detail == f"falta: clima de {LAST}" and not store.forecasts
    assert report.problems == [f"clima de {LAST}: NOAA respondeu 404"]


def test_a_hole_is_filled_a_few_days_at_a_time(asked) -> None:
    holes = tuple(LAST - timedelta(days=n) for n in range(10, 17))
    store = full_store(skip=holes)
    assert go(store).status == "failed" and not store.forecasts
    first = [day for day in asked["detections"] if day in holes]
    assert len(first) == 4 and asked["detections"][0] == LAST and asked["detections"][-2:] == [LAST - timedelta(days=n) for n in (1, 2)]
    assert go(store).status == "saved"
    # Do clima antigo só a chuva é usada; o resto nem ocupa espaço no banco.
    assert set(holes) <= set(store.rain) and not set(holes) & set(store.air)


def test_a_much_smaller_day_does_not_replace_the_stored_one(asked, monkeypatch: pytest.MonkeyPatch) -> None:
    store = full_store()
    kept = store.cells[LAST]

    async def half(day, today):
        found = day_cells(day)
        n = len(found.cells) // 2
        return DayCells(found.cells[:n], found.counts[:n], found.power[:n], {"N20": 500, "N21": 440})

    monkeypatch.setattr(forecast, "collect_detections", half)
    report = go(store)
    assert store.cells[LAST] == kept and report.status == "saved" and len(report.problems) == 3


def detection(satellite: str = "N20", day: date = LAST, **changes) -> Detection:
    return Detection(**{"latitude": -10.0, "longitude": -55.0, "frp": 3.0, "satellite": satellite, "confidence": "n", "daynight": "D",
                        "acquired_at": datetime(day.year, day.month, day.day, 23, tzinfo=timezone.utc), **changes})  # fmt: skip


def collect(monkeypatch: pytest.MonkeyPatch, day: date, *groups: list[Detection]):
    async def sources(*, day):
        return [SourceCsv(name, "", group, 0) for name, group in zip(("a", "b"), groups)]

    monkeypatch.setattr(forecast, "fetch_sources", sources)
    return asyncio.run(forecast.collect_detections(day, TODAY))


def test_both_satellites_are_added_in_each_hexagon(monkeypatch: pytest.MonkeyPatch) -> None:
    found = collect(monkeypatch, LAST, [detection(), detection(frp=9.5)], [detection("N21", frp=4.0), detection("N21", latitude=40.0)])
    assert found.by_satellite == {"N20": 2, "N21": 2} and sorted(found.counts.tolist()) == [1, 3] and found.power[found.counts == 3] == [9.5]
    again = forecast.unpack_day(forecast.pack_cells(found.cells), found.amounts())
    assert all(np.array_equal(getattr(again, name), getattr(found, name)) for name in ("cells", "counts", "power"))


def test_a_recent_day_needs_the_end_of_the_day_from_both_satellites(monkeypatch: pytest.MonkeyPatch) -> None:
    early = {"acquired_at": datetime(LAST.year, LAST.month, LAST.day, 21, 59, tzinfo=timezone.utc)}
    for second in ([], [detection("N21", **early)]):
        with pytest.raises(FirmsError, match=r"ainda não chegou \(N21\)"):
            collect(monkeypatch, LAST, [detection()], second)
    with pytest.raises(FirmsError, match="outro dia"):
        collect(monkeypatch, LAST, [detection(day=TODAY - timedelta(days=4))], [detection()])


def test_an_old_silent_day_is_an_outage_and_counts_as_it_is(monkeypatch: pytest.MonkeyPatch) -> None:
    old = TODAY - timedelta(days=4)
    assert collect(monkeypatch, old, [detection(day=old)], []).by_satellite == {"N20": 1, "N21": 0}
    empty = collect(monkeypatch, old, [], [])
    assert empty.by_satellite == {"N20": 0, "N21": 0}
    assert len(forecast.unpack_day(forecast.pack_cells(empty.cells), empty.amounts()).cells) == 0


def test_a_newest_day_far_below_normal_gives_no_forecast(asked, monkeypatch: pytest.MonkeyPatch) -> None:
    async def few(day, today):
        return replace(day_cells(day), by_satellite={"N20": 500, "N21": 249 if day == LAST else 500})

    monkeypatch.setattr(forecast, "collect_detections", few)
    store = full_store(skip=(LAST,))
    report = go(store)
    assert (report.status, report.detail) == ("failed", f"falta: parte das detecções de {LAST} (N21)") and not store.forecasts


def test_normal_is_the_two_weeks_before_and_not_the_whole_history() -> None:
    def days(old: int, recent: int, newest: int) -> dict[date, Stored]:
        counts = [newest] + [recent] * 14 + [old] * 46
        return {LAST - timedelta(days=n): Stored({"N20": 500, "N21": count}, True, True) for n, count in enumerate(counts)}

    missing = lambda *counts: forecast.what_is_missing(days(*counts), MODEL, LAST)  # noqa: E731
    assert missing(100, 1000, 499) == [f"parte das detecções de {LAST} (N21)"]
    assert missing(1000, 100, 50) == []


def test_gaps_rotate_so_that_a_bad_day_does_not_block_the_others(asked, monkeypatch: pytest.MonkeyPatch) -> None:
    async def never(day, today):
        asked["detections"].append(day)
        raise FirmsError("fora do ar")

    monkeypatch.setattr(forecast, "collect_detections", never)
    tried = set()
    for later in range(3):
        today = TODAY + timedelta(days=later)
        # Os mesmos nove buracos, todos fora dos dias recentes.
        holes = {LAST - timedelta(days=n) for n in range(10, 19)}
        store = full_store(skip=tuple(holes))
        asked["detections"].clear()
        asyncio.run(run_forecast(store, MODEL, today))
        tried |= holes & set(asked["detections"])
    assert tried == holes


def test_an_outage_stored_as_zero_is_reported(asked, monkeypatch: pytest.MonkeyPatch) -> None:
    old = LAST - timedelta(days=20)

    async def silent(day, today):
        return replace(day_cells(day), by_satellite={"N20": 500, "N21": 0 if day == old else 500})

    monkeypatch.setattr(forecast, "collect_detections", silent)
    report = go(full_store(skip=(old,)))
    assert report.status == "saved" and report.problems == [f"{old}: sem detecções de N21; guardado como zero"]


def test_out_of_time_nothing_else_is_asked(asked) -> None:
    store = full_store(skip=(LAST,))
    report = go(store, budget=-1)
    assert report.status == "failed" and report.problems == ["sem tempo para buscar tudo nesta execução"]
    assert asked == {"detections": [], "weather": []}


def test_the_newest_weather_comes_before_the_updates(asked, monkeypatch: pytest.MonkeyPatch) -> None:
    # Cada busca leva 60 s: depois das duas primeiras, o prazo acabou.
    clock = SimpleNamespace(monotonic=lambda: 60 * (len(asked["detections"]) + len(asked["weather"])))
    monkeypatch.setattr(forecast, "time", clock)
    store = full_store(skip=(LAST,))
    assert go(store).status == "saved" and asked == {"detections": [LAST], "weather": [LAST]}


def test_weather_is_packed_without_losing_the_two_decimals() -> None:
    values = np.array([[602.94, 0.0, 0.01], [-70.11, 51.99, 1.23]], np.float32)
    assert np.array_equal(forecast.unpack_weather(forecast.pack_weather(values), 3), values)


def noaa(monkeypatch: pytest.MonkeyPatch, answer) -> list[str]:
    seen: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return answer(request)

    client = httpx.AsyncClient
    monkeypatch.setattr(forecast.httpx, "AsyncClient", lambda **options: client(transport=httpx.MockTransport(handle), **options))
    return seen


def index_of(ahead: int) -> str:
    names = [*(f.format(start=ahead - 6, end=ahead) for f in FIELDS), "FIM:surface:x"]
    return "\n".join(f"{i + 1}:{i * 10}:d=2026123018:{name}:" for i, name in enumerate(names))


@pytest.mark.parametrize("lead", [1, 4])
def test_the_weather_comes_in_order_from_the_run_of_the_day_before(monkeypatch: pytest.MonkeyPatch, lead: int) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        ahead = int(request.url.path.removesuffix(".idx")[-3:])
        if request.url.path.endswith(".idx"):
            return httpx.Response(200, text=index_of(ahead))
        first = int(request.headers["range"].split("=")[1].split("-")[0])
        return httpx.Response(206, content=f"{ahead:03}-{first:04}  ".encode())

    seen = noaa(monkeypatch, answer)
    got = {}
    monkeypatch.setattr(forecast, "weather_of", lambda data, run, *points: got.update(data=data, run=run) or np.zeros((7, 1)))
    asyncio.run(forecast.fetch_weather(LAST, (np.zeros(1), np.zeros(1)), lead))
    assert got["run"] == LAST and got["data"].decode().split() == [f"{ahead:03}-{n * 10:04}" for ahead in steps(lead) for n in range(6)]
    assert len(seen) == 28 and all(url.startswith("https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.20261230/18/atmos/") for url in seen)


@pytest.mark.parametrize("answer", [httpx.Response(404), httpx.Response(200, text="<html>")])
def test_a_strange_noaa_answer_is_an_error(monkeypatch: pytest.MonkeyPatch, answer: httpx.Response) -> None:
    noaa(monkeypatch, lambda request: httpx.Response(answer.status_code, content=answer.content))
    with pytest.raises(WeatherError):
        asyncio.run(forecast.fetch_weather(LAST, (np.zeros(1), np.zeros(1))))


def test_a_huge_noaa_answer_is_cut(monkeypatch: pytest.MonkeyPatch) -> None:
    noaa(monkeypatch, lambda request: httpx.Response(200, content=b"x" * 4_000_001))
    with pytest.raises(WeatherError, match="grande demais"):
        asyncio.run(forecast.fetch_weather(LAST, (np.zeros(1), np.zeros(1))))


def test_a_piece_with_the_wrong_length_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def short(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(".idx"):
            return httpx.Response(200, text=index_of(int(request.url.path.removesuffix(".idx")[-3:])))
        return httpx.Response(206, content=b"curto")

    noaa(monkeypatch, short)
    with pytest.raises(WeatherError, match="incompleta"):
        asyncio.run(forecast.fetch_weather(LAST, (np.zeros(1), np.zeros(1))))


def test_the_route_is_protected_and_reports(monkeypatch: pytest.MonkeyPatch, asked) -> None:
    from contextlib import asynccontextmanager

    store = full_store()

    @asynccontextmanager
    async def opened():
        yield store, MODEL

    monkeypatch.setattr(main_module, "open_forecast", opened)
    monkeypatch.setattr(main_module, "today_utc", lambda: TODAY)
    client = TestClient(main_module.app)
    monkeypatch.delenv("CRON_SECRET", raising=False)
    monkeypatch.setattr("app.forecast_model.load_model", lambda path: next(model for lead, model in AHEAD.items() if path == path_for(lead)))
    assert client.get("/api/cron/forecast").status_code == 503
    monkeypatch.setenv("CRON_SECRET", "s3gredo")
    assert client.get("/api/cron/forecast").status_code == 401 and not store.forecasts
    right = {"Authorization": "Bearer s3gredo"}
    answer = client.get("/api/cron/forecast", headers=right)
    assert answer.status_code == 200 and answer.json()["status"] == "saved" and answer.json()["day"] == "2026-12-31"
    assert answer.json()["ahead"] == ["2027-01-01", "2027-01-02", "2027-01-03"]
    assert 20 < answer.json()["memory_mb"] < 4000
    store.forecasts.clear()
    del store.rain[LAST - timedelta(days=30)]
    monkeypatch.setattr(forecast, "MAX_RECOVERED_DAYS", 0)

    async def fails(run, points):
        raise WeatherError("fora do ar")

    monkeypatch.setattr(forecast, "fetch_weather", fails)
    assert client.get("/api/cron/forecast", headers=right).status_code == 502


def test_the_forecast_runs_after_the_daily_collection() -> None:
    import json
    from pathlib import Path

    crons = json.loads((Path(__file__).resolve().parents[2] / "vercel.json").read_text())["crons"]
    assert crons == [{"path": "/api/cron/daily", "schedule": "0 6 * * *"}, {"path": "/api/cron/forecast", "schedule": "0 7 * * *"}]


def test_the_site_starts_without_loading_the_forecast() -> None:
    import subprocess
    import sys

    code = "import sys; sys.modules['h3'] = None; import app.main; assert not any(name.startswith('app.forecast') for name in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0
