"""Histórico diário (#9): agregação, fuso do dia, 404, upsert idempotente e rotas.

Nada aqui precisa de DATABASE_URL: o banco é trocado por um store em memória que
segue a mesma regra do upsert (recalcular a linha do zero, nunca somar).
"""
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app import history, main as main_module, sipam
from app.brazil import BrazilMask
from app.db import UPSERT_SQL, upsert_params
from app.history import DaySummary, aggregate, build_day, fetch_utc_day, run_daily, today_in_sao_paulo
from app.sipam import SipamError, SipamNotFound, fetch_detections

FIXTURE = Path(__file__).parent / "fixtures" / "censipam_sample.json"
FETCHED = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)

# Pontos dentro do Brasil (Cuiabá, MT, e Belém, PA) para controlar horário e FRP.
CUIABA = (-56.1, -15.6)
BELEM = (-48.5, -1.45)


def record(id_: int, when: str, frp: float, where: tuple[float, float] = CUIABA) -> dict:
    return {
        "id": id_,
        "frp": frp,
        "satelite": "NOAA-21",
        "confidence": "n",
        "dt_aquisicao": when,
        "geom": {"type": "Point", "coordinates": list(where)},
    }


@pytest.fixture(scope="module")
def mask() -> BrazilMask:
    return BrazilMask.load()


# --- agregação -------------------------------------------------------------


def test_sums_match_total_on_real_fixture(mask: BrazilMask) -> None:
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
    days = {
        datetime.fromisoformat(r["dt_aquisicao"].replace("Z", "+00:00")).astimezone(history.SAO_PAULO).date()
        for r in raw
        if "dt_aquisicao" in r  # a fixture tem um registro inválido de propósito
    }
    for day in days:
        summary = aggregate(raw, [], mask, day, today=date(2030, 1, 1), fetched_at=FETCHED)
        assert sum(summary.by_state.values()) == summary.total_detections
        assert sum(summary.by_frp_band.values()) == summary.total_detections
        assert summary.total_source <= len(raw)


def test_frp_bands_use_the_five_legend_bands(mask: BrazilMask) -> None:
    raw = [
        record(1, "2026-12-18T16:00:00Z", 1.0),
        record(2, "2026-12-18T16:00:00Z", 5.0),
        record(3, "2026-12-18T16:00:00Z", 20.0),
        record(4, "2026-12-18T16:00:00Z", 60.0),
        record(5, "2026-12-18T16:00:00Z", 200.0),
        record(6, "2026-12-18T16:00:00Z", 300.0, BELEM),
    ]
    summary = aggregate(raw, [], mask, date(2026, 12, 18), today=date(2026, 12, 20), fetched_at=FETCHED)
    assert summary.by_frp_band == {"0": 1, "1": 1, "2": 1, "3": 1, "4": 2}
    assert summary.by_state == {"MT": 5, "PA": 1}
    assert summary.total_detections == 6


def test_points_outside_brazil_are_not_counted(mask: BrazilMask) -> None:
    raw = [record(1, "2026-12-18T16:00:00Z", 3.0), record(2, "2026-12-18T16:00:00Z", 3.0, (-60.0, 5.5))]
    summary = aggregate(raw, [], mask, date(2026, 12, 18), today=date(2026, 12, 20), fetched_at=FETCHED)
    assert summary.total_detections == 1
    assert summary.total_source == 2


def test_day_is_the_sao_paulo_civil_day(mask: BrazilMask) -> None:
    raw_day = [  # ?data=2026-12-18 (dia UTC)
        record(1, "2026-12-18T03:10:00Z", 3.0),  # 00:10 em SP, dia 18
        record(2, "2026-12-18T02:59:00Z", 3.0),  # 23:59 em SP, dia 17: fica para D-1
    ]
    raw_next = [  # ?data=2026-12-19
        record(3, "2026-12-19T02:30:00Z", 3.0),  # 23:30 em SP, ainda dia 18: cauda
        record(4, "2026-12-19T16:00:00Z", 3.0),  # dia 19: não entra
    ]
    summary = aggregate(raw_day, raw_next, mask, date(2026, 12, 18), today=date(2026, 12, 20), fetched_at=FETCHED)
    assert summary.total_detections == 2
    assert summary.outside_day == 1
    assert summary.total_source == 2


def test_today_is_never_complete(mask: BrazilMask) -> None:
    raw = [record(1, "2026-12-20T12:00:00Z", 3.0)]
    summary = aggregate(raw, [], mask, date(2026, 12, 20), today=date(2026, 12, 20), fetched_at=FETCHED)
    assert summary.is_complete is False


def test_today_in_sao_paulo_crosses_midnight_utc() -> None:
    assert today_in_sao_paulo(datetime(2026, 12, 20, 2, 0, tzinfo=timezone.utc)) == date(2026, 12, 19)
    assert today_in_sao_paulo(datetime(2026, 12, 20, 3, 0, tzinfo=timezone.utc)) == date(2026, 12, 20)


# --- 404 -------------------------------------------------------------------


def _mock_sipam(monkeypatch: pytest.MonkeyPatch, status: int, payload: object = None) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=payload if payload is not None else {"detail": "x"})

    real_client = httpx.AsyncClient

    def factory(**kwargs):
        return real_client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(sipam.httpx, "AsyncClient", factory)


def test_live_panel_keeps_404_as_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    _mock_sipam(monkeypatch, 404)
    assert asyncio.run(fetch_detections(hours=12)) == []


def test_history_sees_404_as_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    _mock_sipam(monkeypatch, 404)
    with pytest.raises(SipamNotFound):
        asyncio.run(fetch_detections(date="2026-06-01", strict_404=True))


def test_404_never_becomes_a_zero(monkeypatch: pytest.MonkeyPatch, mask: BrazilMask) -> None:
    _mock_sipam(monkeypatch, 404)
    for day in (date(2026, 6, 1), date(2026, 12, 18)):
        assert asyncio.run(fetch_utc_day(day)) is None
        assert build_day(day, None, [], mask, today=date(2026, 12, 20), fetched_at=FETCHED) is None


def test_server_error_is_not_turned_into_zero(monkeypatch: pytest.MonkeyPatch, mask: BrazilMask) -> None:
    _mock_sipam(monkeypatch, 502)
    with pytest.raises(SipamError) as info:
        asyncio.run(fetch_utc_day(date(2026, 12, 18)))
    assert not isinstance(info.value, SipamNotFound)


# --- upsert e job ----------------------------------------------------------


class MemoryStore:
    """Mesma semântica do ON CONFLICT DO UPDATE: substitui a linha inteira."""

    def __init__(self, rows: dict[date, DaySummary] | None = None) -> None:
        self.rows: dict[date, DaySummary] = dict(rows or {})

    async def upsert(self, summary: DaySummary) -> None:
        self.rows[summary.date] = summary

    async def complete_days(self, start: date, end: date) -> list[dict]:
        return [
            {
                "date": s.date,
                "total_detections": s.total_detections,
                "by_state": s.by_state,
                "by_frp_band": s.by_frp_band,
                "is_complete": s.is_complete,
            }
            for s in sorted(self.rows.values(), key=lambda s: s.date)
            if s.is_complete and start <= s.date <= end
        ]

    async def last_complete_date(self) -> date | None:
        complete = [s.date for s in self.rows.values() if s.is_complete]
        return max(complete) if complete else None


def test_upsert_sql_replaces_and_never_adds() -> None:
    sql = " ".join(UPSERT_SQL.split())
    assert "ON CONFLICT (date) DO UPDATE SET" in sql
    assert "total_detections = EXCLUDED.total_detections" in sql
    assert "daily_summary.total_detections +" not in sql


def test_upsert_params_are_deterministic(mask: BrazilMask) -> None:
    raw = [record(1, "2026-12-18T16:00:00Z", 3.0)]
    first = aggregate(raw, [], mask, date(2026, 12, 18), today=date(2026, 12, 20), fetched_at=FETCHED)
    second = aggregate(raw, [], mask, date(2026, 12, 18), today=date(2026, 12, 20), fetched_at=FETCHED)
    a, b = upsert_params(first), upsert_params(second)
    assert a["by_state"].obj == b["by_state"].obj
    assert {k: v for k, v in a.items() if k not in ("by_state", "by_frp_band")} == {
        k: v for k, v in b.items() if k not in ("by_state", "by_frp_band")
    }


def _fake_fetch(responses: dict[str, object]):
    async def fake(*, date=None, strict_404=False, timeout=0, **_):
        value = responses[date]
        if isinstance(value, Exception):
            raise value
        return value

    return fake


def test_job_twice_gives_the_same_totals(monkeypatch: pytest.MonkeyPatch, mask: BrazilMask) -> None:
    monkeypatch.setattr(
        history,
        "fetch_detections",
        _fake_fetch(
            {
                "2026-12-19": [record(1, "2026-12-19T16:00:00Z", 3.0), record(2, "2026-12-19T16:00:00Z", 30.0)],
                "2026-12-18": [record(3, "2026-12-18T16:00:00Z", 3.0)],
                "2026-12-17": SipamNotFound("404"),
                "2026-12-20": [],
            }
        ),
    )
    store = MemoryStore()
    asyncio.run(run_daily(store, mask, today=date(2026, 12, 20)))
    snapshot = {d: (s.total_detections, s.by_state, s.by_frp_band) for d, s in store.rows.items()}
    asyncio.run(run_daily(store, mask, today=date(2026, 12, 20)))
    assert {d: (s.total_detections, s.by_state, s.by_frp_band) for d, s in store.rows.items()} == snapshot
    assert snapshot[date(2026, 12, 19)][0] == 2
    assert date(2026, 12, 17) not in snapshot  # 404 não grava zero


def test_404_keeps_a_real_total(monkeypatch: pytest.MonkeyPatch, mask: BrazilMask) -> None:
    stored = DaySummary(
        date(2026, 12, 17), 5000, 7000, {"MT": 5000}, {"0": 5000, "1": 0, "2": 0, "3": 0, "4": 0}, True, FETCHED
    )
    monkeypatch.setattr(
        history,
        "fetch_detections",
        _fake_fetch({"2026-12-20": [], "2026-12-19": [], "2026-12-18": [], "2026-12-17": SipamNotFound("404")}),
    )
    store = MemoryStore({stored.date: stored})
    results = {r.date: r for r in asyncio.run(run_daily(store, mask, today=date(2026, 12, 20)))}
    assert store.rows[date(2026, 12, 17)] == stored
    assert results[date(2026, 12, 17)].status == "not_found"


def test_failed_day_keeps_the_previous_row(monkeypatch: pytest.MonkeyPatch, mask: BrazilMask) -> None:
    previous = DaySummary(
        date=date(2026, 12, 18),
        total_detections=99,
        total_source=120,
        by_state={"MT": 99},
        by_frp_band={"0": 99, "1": 0, "2": 0, "3": 0, "4": 0},
        is_complete=True,
        fetched_at=FETCHED,
    )
    monkeypatch.setattr(
        history,
        "fetch_detections",
        _fake_fetch(
            {
                "2026-12-19": [record(1, "2026-12-19T16:00:00Z", 3.0)],
                "2026-12-18": SipamError("tempo esgotado ao consultar a fonte"),
                "2026-12-17": [],
                "2026-12-20": [],
            }
        ),
    )
    store = MemoryStore({previous.date: previous})
    results = asyncio.run(run_daily(store, mask, today=date(2026, 12, 20)))
    assert store.rows[date(2026, 12, 18)] == previous
    assert {r.date: r.status for r in results}[date(2026, 12, 18)] == "failed"


# --- rotas -----------------------------------------------------------------


def _use_store(monkeypatch: pytest.MonkeyPatch, store: MemoryStore) -> None:
    @asynccontextmanager
    async def fake_open_store():
        yield store

    monkeypatch.setattr(main_module, "open_store", fake_open_store)


def test_historico_without_database_url_is_503(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with TestClient(main_module.app) as client:
        assert client.get("/api/historico").status_code == 503
        assert client.get("/api/health").status_code == 200


def test_historico_returns_complete_days_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    yesterday = today_in_sao_paulo().toordinal() - 1
    rows = {}
    for offset, complete in [(0, True), (1, True), (2, False), (40, True)]:
        day = date.fromordinal(yesterday - offset)
        rows[day] = DaySummary(day, 10 + offset, 10, {"MT": 10 + offset}, {"0": 10 + offset}, complete, FETCHED)
    _use_store(monkeypatch, MemoryStore(rows))

    with TestClient(main_module.app) as client:
        body = client.get("/api/historico?dias=30").json()

    dates = [d["date"] for d in body["days"]]
    assert dates == sorted(dates)
    assert len(dates) == 2  # o incompleto e o de 40 dias atrás ficam de fora
    assert body["meta"]["available_days"] == 2
    assert body["meta"]["last_complete_date"] == date.fromordinal(yesterday).isoformat()
    assert all("coordinates" not in json.dumps(d) for d in body["days"])


@pytest.mark.parametrize("dias", [0, 366, "abc"])
def test_historico_validates_dias(dias: object) -> None:
    with TestClient(main_module.app) as client:
        assert client.get(f"/api/historico?dias={dias}").status_code == 422


def test_cron_requires_secret_when_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    _use_store(monkeypatch, MemoryStore())
    monkeypatch.setattr(history, "fetch_detections", _fake_fetch({}))
    with TestClient(main_module.app) as client:
        assert client.get("/api/cron/daily").status_code == 401
        assert client.get("/api/cron/daily", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_cron_runs_with_the_right_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    store = MemoryStore()
    _use_store(monkeypatch, store)

    async def fake(*, date=None, **_):
        return [record(1, f"{date}T16:00:00Z", 3.0)]

    monkeypatch.setattr(history, "fetch_detections", fake)
    with TestClient(main_module.app) as client:
        response = client.get("/api/cron/daily", headers={"Authorization": "Bearer s3cret"})
    assert response.status_code == 200
    assert [d["status"] for d in response.json()["days"]] == ["saved"] * 3
    assert len(store.rows) == 3


def test_cron_without_secret_does_not_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CRON_SECRET", raising=False)
    store = MemoryStore()
    _use_store(monkeypatch, store)
    called = False

    async def fake(**_):
        nonlocal called
        called = True
        return []

    monkeypatch.setattr(history, "fetch_detections", fake)
    with TestClient(main_module.app) as client:
        response = client.get("/api/cron/daily", headers={"Authorization": "Bearer "})
    assert response.status_code == 503
    assert called is False and store.rows == {}


def test_cron_without_database_is_503(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with TestClient(main_module.app) as client:
        assert client.get("/api/cron/daily", headers={"Authorization": "Bearer s3cret"}).status_code == 503


# --- correções da revisão --------------------------------------------------


def test_schema_change_fails_instead_of_saving_zero(mask: BrazilMask) -> None:
    raw = [{"id": i, "renamed_field": 1} for i in range(10)]
    with pytest.raises(SipamError):
        aggregate(raw, [], mask, date(2026, 12, 18), today=date(2026, 12, 20), fetched_at=FETCHED)


def test_a_hanging_day_fails_within_the_day_deadline(monkeypatch: pytest.MonkeyPatch, mask: BrazilMask) -> None:
    async def fake(*, date=None, **_):
        if date == "2026-12-18":
            await asyncio.sleep(10)
        return [record(1, f"{date}T16:00:00Z", 3.0)]

    monkeypatch.setattr(history, "fetch_detections", fake)
    monkeypatch.setattr(history, "CRON_DAY_TIMEOUT_SECONDS", 0.05)
    store = MemoryStore()
    results = {r.date: r for r in asyncio.run(run_daily(store, mask, today=date(2026, 12, 20)))}
    assert results[date(2026, 12, 18)].status == "failed"
    assert results[date(2026, 12, 17)].status == "failed"  # a cauda de 17 é ?data=18
    assert results[date(2026, 12, 19)].status == "saved"
    assert date(2026, 12, 18) not in store.rows


def test_backfill_does_not_save_the_partial_window_edge(monkeypatch: pytest.MonkeyPatch, mask: BrazilMask) -> None:
    from scripts import backfill

    async def fake_fetch_utc_day(utc_day, *, timeout):
        if utc_day < date(2026, 7, 27) or utc_day == date(2026, 7, 30):
            return None  # 404 antes da janela; e uma lacuna dentro dela
        return [record(1, f"{utc_day.isoformat()}T16:44:00Z", 3.0)]

    saved: list[date] = []

    class Store:
        async def upsert(self, summary: DaySummary) -> None:
            saved.append(summary.date)

    monkeypatch.setattr(backfill, "fetch_utc_day", fake_fetch_utc_day)
    monkeypatch.setattr(backfill, "PAUSE_SECONDS", 0)
    days = [date(2026, 7, 25) + timedelta(days=i) for i in range(7)]
    code = asyncio.run(backfill.run(days, mask, today=date(2026, 12, 20), store=Store(), skip=set()))
    assert code == 0
    # 07-27 é a borda (não gravada); 07-30 deu 404 dentro da janela (lacuna, não vira zero).
    assert saved == [date(2026, 7, 28), date(2026, 7, 29), date(2026, 7, 31)]


# --- ?data= é o dia UTC: cauda de D+1 (2026-12-21) ----------------------------


def test_rollover_at_0258z_goes_to_the_previous_sao_paulo_day(mask: BrazilMask) -> None:
    # Medido na fonte: ?data=2026-12-06 começa às 02:58Z, que é 23:58 de 05/12 em São Paulo.
    data_05 = [record(1, "2026-12-05T16:00:00Z", 3.0)]
    data_06 = [record(2, "2026-12-06T02:58:00Z", 3.0, BELEM), record(3, "2026-12-06T16:00:00Z", 3.0)]
    data_07 = [record(4, "2026-12-07T16:00:00Z", 3.0)]
    today = date(2026, 12, 20)

    day_05 = build_day(date(2026, 12, 5), data_05, data_06, mask, today=today, fetched_at=FETCHED)
    day_06 = build_day(date(2026, 12, 6), data_06, data_07, mask, today=today, fetched_at=FETCHED)

    assert day_05 is not None and day_06 is not None
    assert day_05.total_detections == 2 and day_05.by_state == {"MT": 1, "PA": 1}
    assert day_06.total_detections == 1 and day_06.outside_day == 1
    assert day_05.total_source == 2 and day_06.total_source == 1
    # Nenhum ponto some nem é contado duas vezes.
    assert day_05.total_detections + day_06.total_detections == 3


def test_404_on_the_next_day_saves_the_day_without_tail(monkeypatch: pytest.MonkeyPatch, mask: BrazilMask) -> None:
    monkeypatch.setattr(
        history,
        "fetch_detections",
        _fake_fetch(
            {
                "2026-12-20": SipamNotFound("404"),  # cauda de 19: não há pontos, não é falha
                "2026-12-19": [record(1, "2026-12-19T16:00:00Z", 3.0), record(2, "2026-12-19T17:00:00Z", 3.0)],
                "2026-12-18": [record(3, "2026-12-18T16:00:00Z", 3.0)],
                "2026-12-17": [record(4, "2026-12-17T16:00:00Z", 3.0)],
            }
        ),
    )
    store = MemoryStore()
    results = {r.date: r for r in asyncio.run(run_daily(store, mask, today=date(2026, 12, 20)))}
    assert results[date(2026, 12, 19)].status == "saved"
    assert store.rows[date(2026, 12, 19)].total_detections == 2
    assert store.rows[date(2026, 12, 19)].is_complete is True


def test_server_error_on_the_next_day_does_not_save_an_undercount(
    monkeypatch: pytest.MonkeyPatch, mask: BrazilMask
) -> None:
    stored = DaySummary(
        date(2026, 12, 19), 50, 60, {"MT": 50}, {"0": 50, "1": 0, "2": 0, "3": 0, "4": 0}, True, FETCHED
    )
    monkeypatch.setattr(
        history,
        "fetch_detections",
        _fake_fetch(
            {
                "2026-12-20": SipamError("a fonte respondeu 502"),
                "2026-12-19": [record(1, "2026-12-19T16:00:00Z", 3.0)],
                "2026-12-18": [record(2, "2026-12-18T16:00:00Z", 3.0)],
                "2026-12-17": [record(3, "2026-12-17T16:00:00Z", 3.0)],
            }
        ),
    )
    store = MemoryStore({stored.date: stored})
    results = {r.date: r for r in asyncio.run(run_daily(store, mask, today=date(2026, 12, 20)))}
    assert results[date(2026, 12, 19)].status == "failed"
    assert "cauda" in (results[date(2026, 12, 19)].detail or "")
    assert store.rows[date(2026, 12, 19)] == stored
    assert results[date(2026, 12, 18)].status == "saved"
