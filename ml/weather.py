"""Previsão do tempo da NOAA (GFS, 0,5 grau) emitida na véspera do dia previsto.

    uv run python weather.py download     # só os campos usados; pode ser interrompido e repetido
    uv run python weather.py aggregate    # resume cada dia em cada hexágono, em weather.npz

Para o dia D+1 usamos a rodada das 18:00 UTC do dia D, publicada antes de D+1 começar. Nunca o
tempo que de fato aconteceu: isso seria usar o futuro. O depósito é público e não pede chave.
"""
from __future__ import annotations

import argparse
import struct
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from functools import partial
from pathlib import Path

import h3.api.basic_int as h3
import httpx
import numpy as np

from history import DATA, START

# O mesmo leitor do site, para o treino e o uso diário lerem igual.
sys.path.append(str(Path(__file__).resolve().parents[1] / "api"))
from app.gfs import CLOUDS, HUMIDITY, RAIN, TEMPERATURE, WIND_EAST, WIND_NORTH, read_field  # noqa: E402

FOLDER = DATA / "weather"
BASE_URL = "https://noaa-gfs-bdp-pds.s3.amazonaws.com"
RUN_HOUR = 18
STEPS = (12, 18, 24, 30)  # 06, 12, 18 e 24 h UTC do dia previsto; chuva e nuvens são das 6 h anteriores
FIELDS = (
    "TMP:2 m above ground:{end} hour fcst",
    "RH:2 m above ground:{end} hour fcst",
    "UGRD:10 m above ground:{end} hour fcst",
    "VGRD:10 m above ground:{end} hour fcst",
    "APCP:surface:{start}-{end} hour acc fcst",
    "TCDC:entire atmosphere:{start}-{end} hour ave fcst",
)
READERS = (TEMPERATURE, HUMIDITY, WIND_EAST, WIND_NORTH, RAIN, CLOUDS)  # na ordem de FIELDS
DAILY = ("temperature", "humidity", "wind", "rain")
CLOUDY = ("cloud_mean", "cloud_max", "cloud_min")
POINTS_PER_DEGREE = 2
# A última rodada prevê 2026-12-20. As seguintes são dos dias do teste final, que ninguém olha antes.
LAST_RUN = date(2026, 12, 19)
THREADS = 8
RETRIES = 4


class WeatherError(RuntimeError):
    pass


def path_of(run: date) -> Path:
    return FOLDER / f"{run:%Y%m%d}.grib2"


def ranges(index: str, step: int) -> list[tuple[int, int]]:
    """Primeiro e último byte de cada campo, na ordem de ``FIELDS``."""
    lines = [line.split(":") for line in index.strip().splitlines()]
    names = [":".join(parts[3:6]) for parts in lines]
    found = []
    for field in FIELDS:
        name = field.format(start=step - 6, end=step)
        places = [i for i, other in enumerate(names) if other == name]
        # A chuva desde o começo da rodada às vezes tem o mesmo nome da de 6 horas; aqui não pode.
        if len(places) != 1 or places[0] + 1 >= len(lines):
            raise WeatherError(f"índice inesperado: {name}")
        found.append((int(lines[places[0]][1]), int(lines[places[0] + 1][1]) - 1))
    return found


def _get(client: httpx.Client, url: str, span: tuple[int, int] | None = None) -> bytes:
    headers = {"Range": f"bytes={span[0]}-{span[1]}"} if span else {}
    for attempt in range(RETRIES):
        try:
            response = client.get(url, headers=headers)
            if response.status_code == (206 if span else 200):
                if not span or len(response.content) == span[1] - span[0] + 1:
                    return response.content
                problem = "pedaço cortado"
            else:
                problem = f"HTTP {response.status_code}"
        except httpx.HTTPError as exc:
            problem = type(exc).__name__
        time.sleep(2**attempt)
    raise WeatherError(problem)


def fetch(client: httpx.Client, run: date) -> None:
    parts = []
    for step in STEPS:
        url = f"{BASE_URL}/gfs.{run:%Y%m%d}/{RUN_HOUR}/atmos/gfs.t{RUN_HOUR}z.pgrb2.0p50.f{step:03}"
        index = _get(client, f"{url}.idx").decode()
        parts += [_get(client, url, span) for span in ranges(index, step)]
    if any(part[:4] != b"GRIB" or part[-4:] != b"7777" for part in parts):
        raise WeatherError("campo cortado")
    path = path_of(run)
    temporary = path.with_suffix(".part")
    temporary.write_bytes(b"".join(parts))
    temporary.replace(path)


def download() -> int:
    FOLDER.mkdir(parents=True, exist_ok=True)
    runs = [START + timedelta(days=n) for n in range((LAST_RUN - START).days + 1)]
    todo = [run for run in runs if not path_of(run).exists()]
    print(f"faltam {len(todo)} de {len(runs)} dias", flush=True)
    failed = []
    with httpx.Client(timeout=60, limits=httpx.Limits(max_connections=THREADS)) as client, ThreadPoolExecutor(THREADS) as pool:
        jobs = [(run, pool.submit(fetch, client, run)) for run in todo]
        for number, (run, job) in enumerate(jobs, 1):
            try:
                job.result()
            except WeatherError as exc:
                failed.append(run)
                print(f"{run} falhou: {exc}", flush=True)
            if number % 50 == 0:
                print(f"{number}/{len(todo)}", flush=True)
    print(f"fim: {len(failed)} dias com falha")
    return 1 if failed else 0


def split(data: bytes) -> list[bytes]:
    messages, at = [], 0
    while at < len(data):
        length = struct.unpack_from(">Q", data, at + 8)[0]
        if length < 16:
            raise WeatherError("arquivo inesperado")
        messages.append(data[at : at + length])
        at += length
    return messages


def summarize(data: bytes, run: date) -> np.ndarray:
    """[campo, latitude, longitude] do dia previsto: temperatura máxima (°C), umidade mínima (%),
    vento máximo (m/s), chuva total (mm) e nuvens (%: média, maior e menor), a partir de quatro horários."""
    start = datetime(run.year, run.month, run.day, RUN_HOUR, tzinfo=timezone.utc)
    messages = split(data)
    if len(messages) != len(STEPS) * len(READERS):
        raise WeatherError(f"{run}: número de campos inesperado")
    hours = []
    for position, message in enumerate(messages):
        step, reader = STEPS[position // len(READERS)], READERS[position % len(READERS)]
        values, made, begin, end = read_field(message, reader)
        if made != start or end != start + timedelta(hours=step) or (end - begin) != timedelta(hours=6 if reader.over is not None else 0):
            raise WeatherError(f"{run}: horário inesperado")
        hours.append(values)
    temperature, humidity, east, north, rain, clouds = (np.stack(hours[i :: len(READERS)]) for i in range(len(READERS)))
    sky = clouds.mean(0), clouds.max(0), clouds.min(0)
    return np.stack([temperature.max(0) - 273.15, humidity.min(0), np.hypot(east, north).max(0), rain.sum(0), *sky])


def at_points(grids: np.ndarray, latitude: np.ndarray, longitude: np.ndarray) -> np.ndarray:
    """[campo, ponto], pela média ponderada dos quatro pontos da grade em volta."""
    y = (90 - latitude) * POINTS_PER_DEGREE
    x = (longitude % 360) * POINTS_PER_DEGREE
    top = np.minimum(y.astype(int), grids.shape[1] - 2)
    left = x.astype(int) % grids.shape[2]
    right = (left + 1) % grids.shape[2]
    down, across = y - top, x - np.floor(x)
    upper = grids[:, top, left] * (1 - across) + grids[:, top, right] * across
    lower = grids[:, top + 1, left] * (1 - across) + grids[:, top + 1, right] * across
    return upper * (1 - down) + lower * down


def _day(run: date, latitude: np.ndarray, longitude: np.ndarray) -> np.ndarray:
    return at_points(summarize(path_of(run).read_bytes(), run), latitude, longitude).astype(np.float32)


def aggregate() -> int:
    """``weather.npz``: a linha d é a rodada do dia d, que prevê o dia d+1."""
    runs = [START + timedelta(days=n) for n in range((LAST_RUN - START).days + 1)]
    if any(not path_of(run).exists() for run in runs):
        raise WeatherError("faltam dias; rode o download antes")
    cells = np.unique(np.load(DATA / "hexes.npz")["cell"])
    centre = np.array([h3.cell_to_latlng(int(cell)) for cell in cells])
    with ProcessPoolExecutor(max_workers=6) as pool:
        days = list(pool.map(partial(_day, latitude=centre[:, 0], longitude=centre[:, 1]), runs, chunksize=8))
    values = np.stack(days, axis=1)
    np.savez(DATA / "weather.npz", start=np.array(START.isoformat()), cell=cells, **dict(zip(DAILY + CLOUDY, values)))
    for name, field in zip(DAILY + CLOUDY, values):
        print(f"{name}: {field.min():.1f} a {field.max():.1f}, mediana {np.median(field):.1f}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["download", "aggregate"])
    sys.exit(download() if parser.parse_args().command == "download" else aggregate())
