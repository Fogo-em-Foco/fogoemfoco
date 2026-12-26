"""Previsão do tempo da NOAA (GFS, 0,5 grau) emitida na véspera do dia previsto.

    uv run python weather.py download     # só os campos usados; pode ser interrompido e repetido
    uv run python weather.py aggregate    # resume cada dia em cada hexágono, em weather.npz
    uv run python weather.py download 2   # a mesma rodada, para dois dias à frente (também 3 e 4)

Para o dia D+1 usamos a rodada das 18:00 UTC do dia D, publicada antes de D+1 começar. Nunca o
tempo que de fato aconteceu: isso seria usar o futuro. O depósito é público e não pede chave.
"""
from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, timedelta
from functools import partial
from pathlib import Path

import h3.api.basic_int as h3
import httpx
import numpy as np

from history import DATA, START

# As mesmas contas do servidor, para o treino e o uso diário lerem igual.
sys.path.append(str(Path(__file__).resolve().parents[1] / "api"))
from app.forecast_inputs import CLOUDY, DAILY  # noqa: E402
from app.forecast_weather import RUN_HOUR, WeatherError, ranges, steps, weather_of  # noqa: E402

BASE_URL = "https://noaa-gfs-bdp-pds.s3.amazonaws.com"
# O último dia previsto. Os seguintes são do teste final, que ninguém olha antes.
LAST_TARGET = date(2026, 12, 20)
THREADS = 8
RETRIES = 4


def name_of(lead: int) -> str:
    return "weather" if lead == 1 else f"weather_{lead}"


def path_of(run: date, lead: int = 1) -> Path:
    return DATA / name_of(lead) / f"{run:%Y%m%d}.grib2"


def runs_for(lead: int) -> list[date]:
    return [START + timedelta(days=n) for n in range((LAST_TARGET - START).days + 1 - lead)]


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


def fetch(client: httpx.Client, run: date, lead: int) -> None:
    parts = []
    for step in steps(lead):
        url = f"{BASE_URL}/gfs.{run:%Y%m%d}/{RUN_HOUR}/atmos/gfs.t{RUN_HOUR}z.pgrb2.0p50.f{step:03}"
        index = _get(client, f"{url}.idx").decode()
        parts += [_get(client, url, span) for span in ranges(index, step)]
    if any(part[:4] != b"GRIB" or part[-4:] != b"7777" for part in parts):
        raise WeatherError("campo cortado")
    path = path_of(run, lead)
    temporary = path.with_suffix(".part")
    temporary.write_bytes(b"".join(parts))
    temporary.replace(path)


def download(lead: int) -> int:
    (DATA / name_of(lead)).mkdir(parents=True, exist_ok=True)
    runs = runs_for(lead)
    todo = [run for run in runs if not path_of(run, lead).exists()]
    print(f"faltam {len(todo)} de {len(runs)} dias", flush=True)
    failed = []
    with httpx.Client(timeout=60, limits=httpx.Limits(max_connections=THREADS)) as client, ThreadPoolExecutor(THREADS) as pool:
        jobs = [(run, pool.submit(fetch, client, run, lead)) for run in todo]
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


def _day(run: date, latitude: np.ndarray, longitude: np.ndarray, lead: int) -> np.ndarray:
    return weather_of(path_of(run, lead).read_bytes(), run, latitude, longitude, lead)


def aggregate(lead: int) -> int:
    """``weather.npz``: a linha d é a rodada do dia d, que prevê o dia d + ``lead``."""
    runs = runs_for(lead)
    if any(not path_of(run, lead).exists() for run in runs):
        raise WeatherError("faltam dias; rode o download antes")
    cells = np.unique(np.load(DATA / "hexes.npz")["cell"])
    centre = np.array([h3.cell_to_latlng(int(cell)) for cell in cells])
    with ProcessPoolExecutor(max_workers=6) as pool:
        days = list(pool.map(partial(_day, latitude=centre[:, 0], longitude=centre[:, 1], lead=lead), runs, chunksize=8))
    values = np.stack(days, axis=1)
    np.savez(DATA / f"{name_of(lead)}.npz", start=np.array(START.isoformat()), cell=cells, **dict(zip(DAILY + CLOUDY, values)))
    for name, field in zip(DAILY + CLOUDY, values):
        print(f"{name}: {field.min():.1f} a {field.max():.1f}, mediana {np.median(field):.1f}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["download", "aggregate"])
    parser.add_argument("lead", nargs="?", type=int, choices=[1, 2, 3, 4], default=1)
    asked = parser.parse_args()
    sys.exit((download if asked.command == "download" else aggregate)(asked.lead))
