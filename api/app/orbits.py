"""Trajetórias do NOAA-20 e do NOAA-21: órbita do CelesTrak, posições calculadas com SGP4.

O CelesTrak só publica a órbita atual. Ela serve para os 30 dias do site: medido em
2026-12-23, em dias até 28 dias antes, menos de 0,01% de 520 mil detecções ficou fora da
faixa que cada satélite enxerga.
"""
from __future__ import annotations

import asyncio
import gzip
import json
import math
from datetime import date, datetime, timedelta, timezone

import httpx
import numpy as np
from sgp4 import omm
from sgp4.api import Satrec

from .config import CELESTRAK_URL, CELESTRAK_TIMEOUT_SECONDS, ORBIT_MAX_AGE_DAYS, SATELLITES

STEP = timedelta(minutes=1)
# Uma volta leva 101,4 minutos: a de "agora" pode começar antes de 00:00 UTC.
LEAD = timedelta(minutes=105)
# Depois da meia-noite, a página segue com estas posições até receber as do dia novo.
TAIL = timedelta(minutes=15)
UNIX_EPOCH_JD = 2440587.5


class OrbitError(RuntimeError):
    """O CelesTrak falhou ou respondeu algo inesperado."""


async def fetch_orbits() -> dict[str, Satrec]:
    """Órbita atual de cada satélite. Ou vêm as duas, ou é falha."""
    async with httpx.AsyncClient(timeout=CELESTRAK_TIMEOUT_SECONDS, follow_redirects=False) as client:
        orbits = await asyncio.gather(*(_fetch_orbit(client, number) for number in SATELLITES.values()))
    return dict(zip(SATELLITES, orbits))


async def _fetch_orbit(client: httpx.AsyncClient, number: int) -> Satrec:
    try:
        response = await client.get(CELESTRAK_URL, params={"CATNR": number, "FORMAT": "json"})
    except httpx.HTTPError as exc:
        raise OrbitError(f"CelesTrak: {exc.__class__.__name__}") from exc
    if response.status_code != 200:
        raise OrbitError(f"CelesTrak respondeu {response.status_code}")
    return parse_orbit(response.text, number)


def parse_orbit(text: str, number: int) -> Satrec:
    """Um satélite desconhecido volta como texto ("No GP data found") e status 200."""
    try:
        (fields,) = json.loads(text)
        orbit = Satrec()
        omm.initialize(orbit, {key: str(value) for key, value in fields.items()})
        epoch = datetime.fromisoformat(fields["EPOCH"]).replace(tzinfo=timezone.utc)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise OrbitError("CelesTrak: formato inesperado") from exc
    if orbit.satnum != number:
        raise OrbitError("CelesTrak: satélite inesperado")
    if abs(datetime.now(timezone.utc) - epoch) > timedelta(days=ORBIT_MAX_AGE_DAYS):
        raise OrbitError("CelesTrak: órbita antiga demais")
    return orbit


def ground_track(orbit: Satrec, start: datetime, steps: int) -> list[list[float]]:
    """``[longitude, latitude]`` do ponto logo abaixo do satélite, um por ``STEP``."""
    days = start.timestamp() / 86400 + np.arange(steps) * (STEP / timedelta(days=1))
    whole = np.floor(days)
    errors, positions, _ = orbit.sgp4_array(UNIX_EPOCH_JD + whole, days - whole)
    # Um número inválido na órbita passa pelo SGP4 sem erro e viraria NaN no JSON.
    if errors.any() or not np.isfinite(positions).all():
        raise OrbitError("SGP4 não calculou a órbita")
    x, y, z = positions.T
    # A Terra gira por baixo da órbita: o ângulo dela (GMST) vira a longitude.
    since_2000 = days + UNIX_EPOCH_JD - 2451545.0
    turn = np.radians((280.46061837 + 360.98564736629 * since_2000) % 360)
    longitude = (np.degrees(np.arctan2(y, x) - turn) + 180) % 360 - 180
    # Latitude geodésica, a dos mapas: até 0,19° diferente da geocêntrica.
    latitude = np.degrees(np.arctan2(z, np.hypot(x, y) * (1 - 0.00669438)))
    return np.column_stack([longitude, latitude]).round(2).tolist()


def encode_day(orbits: dict[str, Satrec], day: date) -> bytes:
    """O dia UTC inteiro, com folga nas pontas: a página não precisa pedir de novo para andar."""
    midnight = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    start = midnight - LEAD
    steps = math.ceil((timedelta(days=1) + LEAD + TAIL) / STEP) + 1
    body = {
        "date": day.isoformat(),
        "source": "CelesTrak",
        "start": start.isoformat().replace("+00:00", "Z"),
        "stepSeconds": int(STEP.total_seconds()),
        "tracks": {name: ground_track(orbit, start, steps) for name, orbit in orbits.items()},
    }
    return gzip.compress(json.dumps(body, separators=(",", ":")).encode(), compresslevel=6)
