from __future__ import annotations

import gzip
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.etree import ElementTree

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


@pytest.mark.parametrize(
    ("host", "location"),
    [
        ("fogoemfoco.ferds.dev", "/pt/"),
        ("FogoEmFoco.ferds.dev:443", "/pt/"),
        ("fireinfocus.ferds.dev", "/en/"),
        ("fogoemfoco.vercel.app", "/en/"),
        ("localhost:8000", "/en/"),
    ],
)
def test_the_address_chooses_the_language_never_the_browser(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, host: str, location: str
) -> None:
    monkeypatch.setattr(main_module, "WEB_DIST", tmp_path)
    with TestClient(main_module.app) as client:
        response = client.get("/", headers={"Host": host, "Accept-Language": "pt-BR,en"}, follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == location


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


CSV = {
    source: (FIXTURES / name).read_text(encoding="utf-8")
    for source, name in (
        ("VIIRS_NOAA20_NRT", "firms_noaa20_sample.csv"),
        ("VIIRS_NOAA21_NRT", "firms_noaa21_sample.csv"),
    )
}


def use_store(
    monkeypatch: pytest.MonkeyPatch,
    raw: dict[str, bytes] | None,
    *,
    broken: bool = False,
    settled: bool = True,
    ready: bytes | Exception | None = None,
    alive: bool = True,
) -> list:
    """Devolve os dias em que os CSV foram pedidos."""
    asked: list = []

    class Store:
        async def ready_day(self, day):
            if isinstance(ready, Exception):
                raise ready
            return ready and (ready, settled)

        async def raw_day(self, day):
            asked.append(day)
            return raw and (raw, settled)

    @asynccontextmanager
    async def fake_open():
        if broken:
            raise RuntimeError("sem banco")
        yield Store()

    Store.alive = alive
    monkeypatch.setattr(main_module, "open_store", fake_open)
    return asked


def get_day(day) -> tuple[int, dict]:
    with TestClient(main_module.app) as client:
        response = client.get("/api/focos", params={"date": day.isoformat()})
    return response.status_code, response.json()


def test_a_past_day_comes_from_the_stored_csv(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = use_fetch(monkeypatch, [])
    asked = use_store(monkeypatch, {source: gzip.compress(text.encode()) for source, text in CSV.items()})
    day = today() - timedelta(days=5)
    status, body = get_day(day)
    assert (status, asked, calls) == (200, [day], [])
    assert body["meta"]["total"] == len(sample())
    times = [feature["properties"]["acquiredAt"] for feature in body["features"]]
    assert times == sorted(times)


def test_today_never_comes_from_the_database(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = use_fetch(monkeypatch, sample())
    asked = use_store(monkeypatch, None)
    assert get_day(today())[0] == 200
    assert (asked, calls) == ([], [{"day": today()}])


@pytest.mark.parametrize("broken", [False, True])
def test_a_day_missing_from_the_database_comes_from_nasa(monkeypatch: pytest.MonkeyPatch, broken: bool) -> None:
    calls = use_fetch(monkeypatch, sample())
    use_store(monkeypatch, None, broken=broken)
    day = today() - timedelta(days=1)
    status, body = get_day(day)
    assert (status, calls, body["meta"]["total"]) == (200, [{"day": day}], len(sample()))


def test_empty_is_only_said_when_the_database_answered(monkeypatch: pytest.MonkeyPatch) -> None:
    use_fetch(monkeypatch, [])
    day = today() - timedelta(days=2)
    use_store(monkeypatch, None)
    status, body = get_day(day)
    assert (status, body["meta"]["total"]) == (200, 0)
    use_store(monkeypatch, None, broken=True)
    assert get_day(day)[0] == 503


def test_the_old_brazil_history_is_gone() -> None:
    with TestClient(main_module.app) as client:
        assert client.get("/api/historico").status_code == 404


def test_day_addresses_open_the_page_of_each_language(tmp_path: Path) -> None:
    for language in ("en", "pt"):
        (tmp_path / language).mkdir()
        (tmp_path / language / "index.html").write_text(f"page {language}")
    client = TestClient(Starlette(routes=[Mount("/", main_module.SiteFiles(directory=tmp_path, html=True))]))
    for path, text in {
        "/en/": "page en",
        "/pt/20122026": "page pt",
        "/en/20122026/": "page en",
        "/pt/20-12-2026": "page pt",
    }.items():
        response = client.get(path)
        assert (response.status_code, response.text) == (200, text), path
        assert response.headers["cache-control"] == "no-cache"
    shared = client.get("/20122026", follow_redirects=False)
    assert (shared.status_code, shared.headers["location"]) == (307, "/en/20122026")
    for path in ("/en/nothing", "/2012", "/fr/20122026", "/en/20122026/x"):
        assert client.get(path, follow_redirects=False).status_code == 404, path


def test_each_public_address_keeps_its_own_language(tmp_path: Path) -> None:
    for language in ("en", "pt"):
        (tmp_path / language).mkdir()
        (tmp_path / language / "index.html").write_text(f"page {language}")
    client = TestClient(Starlette(routes=[Mount("/", main_module.SiteFiles(directory=tmp_path, html=True))]))

    def answer(host: str, path: str) -> str:
        response = client.get(path, headers={"Host": host}, follow_redirects=False)
        return response.headers["location"] if response.status_code == 307 else response.text

    portuguese, english = "fogoemfoco.ferds.dev", "fireinfocus.ferds.dev"
    assert answer(portuguese, "/pt/20122026") == "page pt"
    assert answer(english, "/en/") == "page en"
    # O endereço manda no idioma, mesmo com o outro no caminho.
    assert answer(portuguese, "/en/") == "/pt/"
    assert answer(portuguese, "/en/20122026") == "/pt/20122026"
    assert answer(english, "/pt/20122026") == "/en/20122026"
    assert answer(portuguese, "/20122026") == "/pt/20122026"
    assert answer(english, "/20122026") == "/en/20122026"
    # No endereço de teste, os dois idiomas continuam juntos.
    assert answer("fogoemfoco.vercel.app", "/pt/") == "page pt"
    assert client.get("/en/nothing", headers={"Host": portuguese}).status_code == 404


@pytest.mark.parametrize(
    ("host", "home"),
    [("fogoemfoco.ferds.dev", "/pt/"), ("fireinfocus.ferds.dev", "/en/")],
)
def test_search_engines_get_the_page_of_each_public_address(host: str, home: str) -> None:
    client = TestClient(main_module.app)
    robots = client.get("/robots.txt", headers={"Host": host})
    assert robots.headers["content-type"].startswith("text/plain")
    assert f"Sitemap: https://{host}/sitemap.xml" in robots.text and "Disallow" not in robots.text
    sitemap = client.get("/sitemap.xml", headers={"Host": host})
    assert sitemap.headers["content-type"].startswith("application/xml")
    assert [item.text for item in ElementTree.fromstring(sitemap.content).iter() if item.tag.endswith("}loc")] == [
        f"https://{host}{home}"
    ]
    assert client.head("/sitemap.xml", headers={"Host": host}).status_code == 200


def test_other_addresses_have_no_sitemap() -> None:
    client = TestClient(main_module.app)
    for path in ("/robots.txt", "/sitemap.xml"):
        assert client.get(path, headers={"Host": "fogoemfoco.vercel.app"}).status_code == 404


@pytest.mark.parametrize(("minutes_left", "status"), [(3, 200), (30, 422)])
def test_a_visitor_clock_slightly_ahead_opens_an_empty_new_day(
    monkeypatch: pytest.MonkeyPatch, minutes_left: int, status: int
) -> None:
    tomorrow = today() + timedelta(days=1)
    midnight = datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=timezone.utc)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return midnight - timedelta(minutes=minutes_left)

    calls = use_fetch(monkeypatch, sample())
    monkeypatch.setattr(main_module, "datetime", Clock)
    answered, body = get_day(tomorrow)
    assert (answered, calls) == (status, [])
    if status == 200:
        assert body["meta"]["total"] == 0


@pytest.mark.parametrize(
    ("age", "in_database", "settled", "seconds"),
    [(0, True, True, None), (1, True, False, 600), (10, True, False, 600), (10, True, True, 86400), (10, False, False, 600)],
)
def test_only_settled_stored_days_stay_long_in_the_cdn(
    monkeypatch: pytest.MonkeyPatch, age: int, in_database: bool, settled: bool, seconds: int | None
) -> None:
    use_fetch(monkeypatch, sample())
    stored = {source: gzip.compress(text.encode()) for source, text in CSV.items()}
    use_store(monkeypatch, stored if in_database else None, settled=settled)
    params = {"date": (today() - timedelta(days=age)).isoformat()}
    with TestClient(main_module.app) as client:
        # A segunda resposta sai da memória do servidor e leva o mesmo cabeçalho.
        answers = [client.get("/api/focos", params=params).headers.get("Vercel-CDN-Cache-Control") for _ in range(2)]
    assert answers[0] == answers[1]
    assert (answers[0] is None) if seconds is None else (f"s-maxage={seconds}," in answers[0])


def test_today_built_before_midnight_stays_out_of_the_cdn_after_it(monkeypatch: pytest.MonkeyPatch) -> None:
    day = today()
    clock = {"now": datetime(day.year, day.month, day.day, 23, 59, tzinfo=timezone.utc)}

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["now"]

    calls = use_fetch(monkeypatch, sample())
    monkeypatch.setattr(main_module, "datetime", Clock)
    with TestClient(main_module.app) as client:
        client.get("/api/focos", params={"date": day.isoformat()})
        clock["now"] += timedelta(minutes=2)
        after = client.get("/api/focos", params={"date": day.isoformat()})
    assert len(calls) == 1
    assert "Vercel-CDN-Cache-Control" not in after.headers


def test_failures_and_rolling_windows_never_reach_the_cdn(monkeypatch: pytest.MonkeyPatch) -> None:
    use_fetch(monkeypatch, [])
    use_store(monkeypatch, None, broken=True)
    with TestClient(main_module.app) as client:
        failed = client.get("/api/focos", params={"date": (today() - timedelta(days=9)).isoformat()})
        rolling = client.get("/api/focos")
    assert failed.status_code == 503
    assert "Vercel-CDN-Cache-Control" not in failed.headers
    assert "Vercel-CDN-Cache-Control" not in rolling.headers


@pytest.mark.parametrize(
    ("age", "in_database", "broken", "stages"),
    [
        (0, True, False, ["firms", "encode"]),
        (5, True, False, ["db-connect", "db-ready", "db-read", "parse", "encode"]),
        (5, False, False, ["db-connect", "db-ready", "db-read", "firms", "encode"]),
        (5, True, True, ["db-failed", "firms", "encode"]),
    ],
)
def test_server_timing_names_each_stage(
    monkeypatch: pytest.MonkeyPatch, age: int, in_database: bool, broken: bool, stages: list[str]
) -> None:
    use_fetch(monkeypatch, sample())
    stored = {source: gzip.compress(text.encode()) for source, text in CSV.items()}
    use_store(monkeypatch, stored if in_database else None, broken=broken)
    params = {"date": (today() - timedelta(days=age)).isoformat()}
    with TestClient(main_module.app) as client:
        built, repeated = (client.get("/api/focos", params=params).headers["Server-Timing"] for _ in range(2))
    assert [re.fullmatch(r"([a-z-]+);dur=\d+", stage)[1] for stage in built.split(", ")] == stages
    assert re.fullmatch(r"memory;dur=\d+", repeated)


@pytest.mark.parametrize(("settled", "seconds"), [(True, 86400), (False, 600)])
def test_a_ready_answer_is_delivered_as_stored(monkeypatch: pytest.MonkeyPatch, settled: bool, seconds: int) -> None:
    calls = use_fetch(monkeypatch, [])
    asked = use_store(monkeypatch, None, ready=gzip.compress(b'{"ready":true}'), settled=settled)
    with TestClient(main_module.app) as client:
        response = client.get("/api/focos", params={"date": (today() - timedelta(days=5)).isoformat()})
    assert (response.status_code, response.json(), calls, asked) == (200, {"ready": True}, [], [])
    assert f"s-maxage={seconds}," in response.headers["Vercel-CDN-Cache-Control"]
    assert re.fullmatch(r"db-connect;dur=\d+, db-ready;dur=\d+", response.headers["Server-Timing"])


@pytest.mark.parametrize("alive", [True, False])
def test_a_failed_ready_read_falls_back(monkeypatch: pytest.MonkeyPatch, alive: bool) -> None:
    """Tabela ausente: monta dos CSV. Conexão perdida: vai à FIRMS."""
    calls = use_fetch(monkeypatch, sample())
    stored = {source: gzip.compress(text.encode()) for source, text in CSV.items()}
    asked = use_store(monkeypatch, stored, ready=RuntimeError("sem tabela"), alive=alive)
    day = today() - timedelta(days=5)
    status, body = get_day(day)
    assert (status, body["meta"]["total"]) == (200, len(sample()))
    assert (asked, calls) == (([day], []) if alive else ([], [{"day": day}]))
