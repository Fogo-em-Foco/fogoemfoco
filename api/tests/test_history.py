"""Histórico antigo do Brasil (SIPAM): congelado, só leitura, até a Fase 3 da V3."""
from __future__ import annotations

import json
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import main as main_module
from app.history import today_in_sao_paulo


class MemoryStore:
    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows

    async def complete_days(self, start: date, end: date) -> list[dict]:
        return sorted(
            (row for row in self.rows if row["is_complete"] and start <= row["date"] <= end),
            key=lambda row: row["date"],
        )

    async def last_complete_date(self) -> date | None:
        return max((row["date"] for row in self.rows if row["is_complete"]), default=None)


def test_today_in_sao_paulo_crosses_midnight_utc() -> None:
    assert today_in_sao_paulo(datetime(2026, 12, 20, 2, 0, tzinfo=timezone.utc)) == date(2026, 12, 19)
    assert today_in_sao_paulo(datetime(2026, 12, 20, 3, 0, tzinfo=timezone.utc)) == date(2026, 12, 20)


def test_historico_without_database_url_is_503(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with TestClient(main_module.app) as client:
        assert client.get("/api/historico").status_code == 503
        assert client.get("/api/health").status_code == 200


def test_historico_returns_complete_days_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    yesterday = today_in_sao_paulo().toordinal() - 1
    rows = [
        {
            "date": date.fromordinal(yesterday - offset),
            "total_detections": 10 + offset,
            "by_state": {"MT": 10 + offset},
            "by_frp_band": {"0": 10 + offset},
            "is_complete": complete,
        }
        for offset, complete in [(0, True), (1, True), (2, False), (40, True)]
    ]

    @asynccontextmanager
    async def fake_open_store():
        yield MemoryStore(rows)

    monkeypatch.setattr(main_module, "open_store", fake_open_store)
    with TestClient(main_module.app) as client:
        body = client.get("/api/historico?dias=30").json()

    dates = [d["date"] for d in body["days"]]
    assert dates == sorted(dates)
    assert len(dates) == 2  # o incompleto e o de 40 dias atrás ficam de fora
    assert body["meta"]["source"] == "SIPAM/CENSIPAM"
    assert body["meta"]["available_days"] == 2
    assert body["meta"]["last_complete_date"] == date.fromordinal(yesterday).isoformat()
    assert all("coordinates" not in json.dumps(d) for d in body["days"])


@pytest.mark.parametrize("dias", [0, 366, "abc"])
def test_historico_validates_dias(dias: object) -> None:
    with TestClient(main_module.app) as client:
        assert client.get(f"/api/historico?dias={dias}").status_code == 422
