from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.responses import FileResponse
from fastapi.testclient import TestClient
from starlette.applications import Starlette
from starlette.routing import Mount

from app import main as main_module
from app.firms import Detection, FirmsError, parse_csv

FIXTURES = Path(__file__).parent / "fixtures"


def sample() -> list[Detection]:
    return [
        detection
        for name in ("firms_noaa20_sample.csv", "firms_noaa21_sample.csv")
        for detection in parse_csv((FIXTURES / name).read_text(encoding="utf-8"))[0]
    ]


def use_fetch(monkeypatch: pytest.MonkeyPatch, detections: list[Detection]) -> list[dict]:
    calls: list[dict] = []

    async def fake_fetch(**kwargs):
        calls.append(kwargs)
        return detections, 0

    monkeypatch.setattr(main_module, "fetch_world", fake_fetch)
    return calls


def today():
    return datetime.now(timezone.utc).date()


def test_focos_returns_the_whole_world_as_geojson(monkeypatch: pytest.MonkeyPatch) -> None:
    detections = sample()
    calls = use_fetch(monkeypatch, detections)
    with TestClient(main_module.app) as client:
        response = client.get("/api/focos", params={"date": today().isoformat()})
        client.get("/api/focos", params={"date": today().isoformat()})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/geo+json"
    assert calls == [{"day": today()}]  # a segunda resposta vem do cache

    body = response.json()
    assert body["type"] == "FeatureCollection"
    assert body["meta"]["source"] == "NASA FIRMS"
    assert body["meta"]["total"] == len(body["features"]) == len(detections)
    last = max(detection.acquired_at for detection in detections)
    assert body["meta"]["lastDetectionAt"] == last.strftime("%Y-%m-%dT%H:%M:%SZ")

    longitudes = [feature["geometry"]["coordinates"][0] for feature in body["features"]]
    assert min(longitudes) < -100 and max(longitudes) > 100  # Américas e Ásia/Oceania
    assert set(body["features"][0]["properties"]) == {
        "frp", "frpBand", "satellite", "dayNight", "confidence", "acquiredAt",
    }  # fmt: skip


def test_focos_is_always_gzipped(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sem gzip, um dia mundial passa dos 4,5 MB da Vercel."""
    use_fetch(monkeypatch, sample())
    with TestClient(main_module.app) as client:
        response = client.get("/api/focos", headers={"Accept-Encoding": "identity"})
    assert response.headers["content-encoding"] == "gzip"


def test_hours_window_is_cut_by_time(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime.now(timezone.utc)
    base = sample()[0]
    inside = base.model_copy(update={"acquired_at": now - timedelta(hours=23)})
    outside = base.model_copy(update={"acquired_at": now - timedelta(hours=25)})
    calls = use_fetch(monkeypatch, [outside, inside])
    with TestClient(main_module.app) as client:
        body = client.get("/api/focos", params={"hours": 24}).json()
    assert body["meta"]["total"] == 1
    assert calls == [{"day": (now - timedelta(hours=24)).date(), "day_range": 2}]


@pytest.mark.parametrize(
    "params",
    [
        {"hours": 12, "date": "2026-12-13"},
        {"date": "13/12/2026"},
        {"date": "2026-02-31"},
        {"date": (today() + timedelta(days=1)).isoformat()},
        {"date": (today() - timedelta(days=30)).isoformat()},
        {"hours": 0},
        {"hours": 25},
    ],
)
def test_focos_rejects_bad_windows(monkeypatch: pytest.MonkeyPatch, params: dict) -> None:
    calls = use_fetch(monkeypatch, [])
    with TestClient(main_module.app) as client:
        assert client.get("/api/focos", params=params).status_code == 422
    assert calls == []


def test_without_key_the_app_starts_and_focos_is_503(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FIRMS_MAP_KEY", raising=False)
    with TestClient(main_module.app) as client:
        assert client.get("/api/health").json() == {"status": "ok", "source": "NASA FIRMS"}
        response = client.get("/api/focos")
    assert response.status_code == 503
    assert response.json()["detail"] == "FIRMS_MAP_KEY não configurada"


def test_source_failure_is_503_and_recovers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main_module, "FAILURE_TTL_SECONDS", 0)

    async def failing(**_):
        raise FirmsError("a FIRMS respondeu 500")

    monkeypatch.setattr(main_module, "fetch_world", failing)
    with TestClient(main_module.app) as client:
        assert client.get("/api/focos").status_code == 503
        use_fetch(monkeypatch, sample())
        assert client.get("/api/focos").status_code == 200


def test_empty_window_is_a_valid_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    use_fetch(monkeypatch, [])
    with TestClient(main_module.app) as client:
        body = client.get("/api/focos").json()
    assert body["features"] == []
    assert body["meta"]["total"] == 0 and body["meta"]["lastDetectionAt"] is None


@pytest.mark.parametrize(
    "value, expected",
    [("pk.public", "pk.public"), (None, None), ("", None), ("sk.secret", None)],
)
def test_config_only_gives_a_public_token(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, value: str | None, expected: str | None
) -> None:
    monkeypatch.delenv("MAPBOX_TOKEN", raising=False)
    if value is not None:
        monkeypatch.setenv("MAPBOX_TOKEN", value)
    with TestClient(main_module.app) as client:
        response = client.get("/api/config")
    assert response.json() == {"mapboxToken": expected}
    assert response.headers["cache-control"] == "no-store"
    assert "sk.secret" not in response.text + caplog.text


def test_root_opens_in_english_whatever_the_browser_asks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(main_module, "WEB_DIST", tmp_path)
    with TestClient(main_module.app) as client:
        response = client.get("/", headers={"Accept-Language": "pt-BR"}, follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/en/"


def test_a_new_page_replaces_the_cached_one_even_with_the_same_size_and_date(tmp_path: Path) -> None:
    # Como em dois deploys na Vercel: mesma data, mesmo tamanho, conteúdo diferente.
    app = Starlette(routes=[Mount("/", main_module.SiteFiles(directory=tmp_path, html=True))])
    page = tmp_path / "pt" / "index.html"
    page.parent.mkdir()

    def publish(text: str) -> None:
        page.write_text(text)
        os.utime(page, (1_540_000_000, 1_540_000_000))

    client = TestClient(app)
    publish("main-AAAA.js")
    first = client.get("/pt/")
    assert first.headers["cache-control"] == "no-cache"
    assert first.headers["content-type"] == "text/html; charset=utf-8"
    assert not {"etag", "last-modified"} & set(first.headers)

    # Quem guardou a página antes desta correção ainda manda os validadores antigos.
    old = FileResponse(page, stat_result=page.stat()).headers
    publish("main-BBBB.js")
    second = client.get("/pt/", headers={"If-None-Match": old["etag"], "If-Modified-Since": old["last-modified"]})
    assert (second.status_code, second.text) == (200, "main-BBBB.js")
