import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main as main_module
from app.sipam import SipamError

FIXTURE = Path(__file__).parent / "fixtures" / "censipam_sample.json"


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))

    async def fake_fetch(*, hours=None, date=None, path="/v1/focos/censipam"):
        return raw

    monkeypatch.setattr(main_module, "fetch_detections", fake_fetch)
    with TestClient(main_module.app) as test_client:
        yield test_client


def test_focos_returns_brazil_only(client: TestClient) -> None:
    response = client.get("/api/focos", params={"hours": 12})
    assert response.status_code == 200

    body = response.json()
    assert body["meta"]["totalSource"] == len(json.loads(FIXTURE.read_text(encoding="utf-8")))
    assert body["meta"]["totalBrazil"] == len(body["hotspots"])
    assert body["meta"]["isSample"] is False
    assert all(spot["state"] for spot in body["hotspots"])
    assert body["meta"]["lastDetectionAt"] is not None


def test_focos_rejects_both_window_parameters(client: TestClient) -> None:
    response = client.get("/api/focos", params={"hours": 12, "date": "2026-12-13"})
    assert response.status_code == 422


def test_focos_rejects_bad_date(client: TestClient) -> None:
    response = client.get("/api/focos", params={"date": "13/12/2026"})
    assert response.status_code == 422


def test_focos_caps_window(client: TestClient) -> None:
    assert client.get("/api/focos", params={"hours": 500}).status_code == 422


def test_focos_reports_source_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    async def failing_fetch(*, hours=None, date=None, path="/v1/focos/censipam"):
        raise SipamError("tempo esgotado ao consultar a fonte")

    monkeypatch.setattr(main_module, "fetch_detections", failing_fetch)
    with TestClient(main_module.app) as test_client:
        response = test_client.get("/api/focos", params={"hours": 3})
    assert response.status_code == 503


def test_empty_window_is_a_valid_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    async def empty_fetch(*, hours=None, date=None, path="/v1/focos/censipam"):
        return []

    monkeypatch.setattr(main_module, "fetch_detections", empty_fetch)
    with TestClient(main_module.app) as test_client:
        response = test_client.get("/api/focos", params={"hours": 1})
    assert response.status_code == 200
    assert response.json()["hotspots"] == []
    assert response.json()["meta"]["lastDetectionAt"] is None
