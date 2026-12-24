"""A resposta guardada no banco tem de ser a mesma que o servidor montaria agora."""
from __future__ import annotations

import asyncio
import gzip
import hashlib
import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from app import geojson
from app.countries import BORDERS_PATH, COAST_SLACK_DEGREES
from app.firms import read_stored
from app.frp import FRP_BANDS
from app.geojson import RESPONSE_VERSION, encode, ready_body
from scripts.backfill import build_ready, parse_args

FIXTURES = Path(__file__).parent / "fixtures"
FETCHED = datetime(2026, 12, 24, 6, 0, tzinfo=timezone.utc)
RAW = {
    "VIIRS_NOAA20_NRT": gzip.compress((FIXTURES / "firms_noaa20_sample.csv").read_bytes()),
    "VIIRS_NOAA21_NRT": gzip.compress((FIXTURES / "firms_noaa21_sample.csv").read_bytes()),
}

# Mudou a resposta ou uma regra dela? Aumente RESPONSE_VERSION e troque estas linhas juntas.
# As regras entram à parte porque a amostra pequena não passa por todas as faixas e costas.
VERSION = 1
ANSWER = "4701f038e7cac6695a34bc8af64d930e04801c097507deafb115a712e36ec845"
BORDERS = "703f6a63ad2b0ea4e3e5f3b2ac84040ba113faabdbfcce50d45ec18f1a084fda"

RULES = ((0, 5, 15, 50, 150), 0.05)


def test_a_different_answer_needs_a_new_version() -> None:
    answer = hashlib.sha256(gzip.decompress(ready_body(RAW, FETCHED))).hexdigest()
    borders = hashlib.sha256(BORDERS_PATH.read_bytes()).hexdigest()
    assert (RESPONSE_VERSION, answer, borders, (FRP_BANDS, COAST_SLACK_DEGREES)) == (VERSION, ANSWER, BORDERS, RULES)


def test_ready_and_live_answers_only_differ_in_the_time_they_were_made() -> None:
    detections, invalid = read_stored(RAW)
    now = datetime(2026, 12, 30, tzinfo=timezone.utc)
    live = json.loads(gzip.decompress(encode(detections, invalid=invalid, generated_at=now)))
    ready = json.loads(gzip.decompress(ready_body(RAW, FETCHED)))
    assert ready["meta"].pop("generatedAt") == "2026-12-24T06:00:00Z"
    live["meta"].pop("generatedAt")
    assert ready == live


def test_an_answer_without_countries_is_never_stored(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(_):
        raise RuntimeError("sem fronteiras")

    monkeypatch.setattr(geojson, "summarize", broken)
    detections, invalid = read_stored(RAW)
    live = json.loads(gzip.decompress(encode(detections, invalid=invalid, generated_at=FETCHED)))
    assert live["meta"]["countries"] is None
    with pytest.raises(RuntimeError):
        ready_body(RAW, FETCHED)


@pytest.mark.parametrize("argv", [["--ready"], ["--ready", "--write", "--start", "2026-12-01"]])
def test_the_one_time_load_refuses_unclear_options(argv: list[str]) -> None:
    with pytest.raises(SystemExit):
        parse_args(argv)
    assert parse_args(["--ready", "--write"]).start is None


def test_a_damaged_day_does_not_stop_the_one_time_load() -> None:
    good, damaged = date(2026, 12, 20), date(2026, 12, 21)
    raw = {good: RAW, damaged: {source: b"not gzip" for source in RAW}}
    saved: dict[date, bytes] = {}

    class Store:
        async def days_without_ready(self):
            return [damaged, good]

        async def raw_with_time(self, day):
            return raw[day], FETCHED

        async def save_ready(self, day, body, fetched_at):
            saved[day] = body

    assert asyncio.run(build_ready(Store())) == 1  # avisa que houve problema
    assert saved == {good: ready_body(RAW, FETCHED)}
