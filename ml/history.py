"""Histórico de detecções para o estudo da V4 (issue #29). Roda só na máquina do autor.

Dentro de ``ml/``, com ``FIRMS_MAP_KEY`` no ambiente:

    set -a; source ../api/.env; set +a
    uv run python history.py download     # baixa o que falta; pode ser interrompido e repetido
    uv run python history.py aggregate    # soma tudo em quadrados de 0,5 grau por dia UTC

Tudo fica em ``ml/data/``, fora do Git. A chave vai no endereço da FIRMS: nenhum erro ou
log deste arquivo repete o endereço.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import logging
import math
import os
import sys
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from statistics import median

import httpx
import numpy as np

# Em nível INFO o httpx registra o endereço completo, com a chave dentro.
logging.getLogger("httpx").setLevel(logging.WARNING)

DATA = Path(__file__).resolve().parent / "data"
BASE_URL = "https://firms.modaps.eosdis.nasa.gov"

# 24 meses, até um dia que já não recebe dados atrasados.
START, END = date(2024, 12, 21), date(2026, 12, 20)
# Até aqui, a versão definitiva (SP). Depois só existe a de tempo quase real (NRT), a do site.
LAST_SP_DAY = date(2026, 9, 30)
SATELLITES = {"N20": "VIIRS_NOAA20", "N21": "VIIRS_NOAA21"}
MAX_DAYS = 5  # limite da FIRMS por consulta

# A chave é a mesma do site: 5.000 transações a cada 10 minutos, e uma consulta de 5 dias do
# mundo custa cerca de 180 (medido em 2026-12-24). O resto fica livre para o site e a coleta.
QUOTA_BUDGET = 3500
REQUEST_COST = 200
PAUSE_SECONDS = 3.0
QUOTA_WAIT_SECONDS = 30.0
RETRIES = 4

CELL_DEGREES = 0.5
ROWS, COLUMNS = 360, 720
NEEDED = ("latitude", "longitude", "acq_date", "satellite", "frp")
MAX_INVALID_SHARE = 0.01
# Um satélite abaixo de metade do normal das duas semanas em volta: falha dele, não queda do fogo.
INCOMPLETE_BELOW = 0.5
NEARBY_DAYS = 7


class HistoryError(RuntimeError):
    """A mensagem nunca contém a chave nem o endereço."""


@dataclass(frozen=True)
class Window:
    satellite: str
    source: str
    start: date
    days: int

    @property
    def path(self) -> Path:
        return DATA / "raw" / f"{self.source}_{self.start}_{self.days}.csv.gz"

    @property
    def dates(self) -> list[date]:
        return [self.start + timedelta(days=offset) for offset in range(self.days)]


def windows(start: date = START, end: date = END) -> list[Window]:
    """Janelas de até 5 dias, sem misturar SP e NRT na mesma."""
    found = []
    day = start
    while day <= end:
        last = LAST_SP_DAY if day <= LAST_SP_DAY else end
        days = min(MAX_DAYS, (min(last, end) - day).days + 1)
        version = "SP" if day <= LAST_SP_DAY else "NRT"
        found += [Window(satellite, f"{name}_{version}", day, days) for satellite, name in SATELLITES.items()]
        day += timedelta(days=days)
    return found


def cell_of(latitude: float, longitude: float) -> int:
    """Quadrado de 0,5 grau, contado do sudoeste. 180 e -180 são o mesmo meridiano."""
    row = min(math.floor((latitude + 90) / CELL_DEGREES), ROWS - 1)
    return row * COLUMNS + math.floor((longitude + 180) / CELL_DEGREES) % COLUMNS


def count_cells(text: str, window: Window, cell_of: Callable[[float, float], int] = cell_of) -> tuple[dict[tuple[date, int], tuple[int, float]], int]:
    """(dia, quadrado) -> (detecções, maior FRP), e as linhas inválidas. Formato inesperado é erro."""
    try:
        return _count_cells(text, window, cell_of)
    except csv.Error:
        raise HistoryError(f"{window.source} {window.start}: a FIRMS devolveu um formato inesperado") from None


def _count_cells(text: str, window: Window, cell_of: Callable[[float, float], int]) -> tuple[dict[tuple[date, int], tuple[int, float]], int]:
    reader = csv.reader(io.StringIO(text))
    position = {name: index for index, name in enumerate(next(reader, ()))}
    # A FIRMS também manda avisos em texto puro: sem o cabeçalho certo, não é dado.
    if not set(NEEDED) <= position.keys():
        raise HistoryError(f"{window.source} {window.start}: a FIRMS devolveu um formato inesperado")
    latitude, longitude, acq_date, satellite, frp = (position[name] for name in NEEDED)
    allowed = {day.isoformat(): day for day in window.dates}
    cells: dict[tuple[date, int], tuple[int, float]] = {}
    total = invalid = 0
    for row in reader:
        if not row:
            continue
        total += 1
        try:
            lat, lon, power = float(row[latitude]), float(row[longitude]), float(row[frp])
            valid = -90 <= lat <= 90 and -180 <= lon <= 180 and 0 <= power < math.inf
            if not valid or row[satellite] != window.satellite:
                raise ValueError
            key = (allowed[row[acq_date]], cell_of(lat, lon))
        except (IndexError, KeyError, ValueError):
            invalid += 1
            continue
        count, highest = cells.get(key, (0, 0.0))
        cells[key] = (count + 1, max(highest, power))
    if invalid > total * MAX_INVALID_SHARE:
        raise HistoryError(f"{window.source} {window.start}: {invalid} de {total} linhas inválidas")
    return cells, invalid


def map_key() -> str:
    key = os.environ.get("FIRMS_MAP_KEY", "").strip()
    if not key:
        raise HistoryError("FIRMS_MAP_KEY não configurada")
    return key


def _get(client: httpx.Client, path: str) -> str:
    try:
        response = client.get(path)
    except httpx.HTTPError as exc:
        raise HistoryError(f"falha de rede: {exc.__class__.__name__}") from None
    if response.status_code != 200:
        raise HistoryError(f"a FIRMS respondeu {response.status_code}")
    return response.text


def wait_for_quota(client: httpx.Client, key: str) -> None:
    while True:
        try:
            used = int(json.loads(_get(client, f"/mapserver/mapkey_status/?MAP_KEY={key}"))["current_transactions"])
        except (KeyError, TypeError, ValueError):
            raise HistoryError("não deu para conferir a cota") from None
        if used + REQUEST_COST <= QUOTA_BUDGET:
            return
        time.sleep(QUOTA_WAIT_SECONDS)


def fetch(client: httpx.Client, key: str, window: Window) -> None:
    """Só grava um arquivo já conferido, e de uma vez: interromper não deixa metade no lugar."""
    wait_for_quota(client, key)
    text = _get(client, f"/api/area/csv/{key}/{window.source}/world/{window.days}/{window.start}")
    cells, invalid = count_cells(text, window)
    # Só avisa: um satélite pode mesmo ter parado. ``aggregate`` lista esses dias para o estudo.
    empty = [str(day) for day in window.dates if not any(found == day for found, _ in cells)]
    if invalid or empty:
        print(f"{window.source} {window.start}: {invalid} linhas inválidas; dias vazios: {', '.join(empty) or 'nenhum'}", flush=True)
    window.path.parent.mkdir(parents=True, exist_ok=True)
    partial = window.path.with_suffix(".partial")
    partial.write_bytes(gzip.compress(text.encode(), 6, mtime=0))
    partial.replace(window.path)


def download() -> int:
    key = map_key()
    missing = [window for window in windows() if not window.path.exists()]
    print(f"faltam {len(missing)} de {len(windows())} janelas", flush=True)
    failed = 0
    with httpx.Client(base_url=BASE_URL, timeout=120, headers={"User-Agent": "fogo-ml/0.1"}) as client:
        for number, window in enumerate(missing, 1):
            for attempt in range(1, RETRIES + 1):
                try:
                    fetch(client, key, window)
                    print(f"{number}/{len(missing)} {window.source} {window.start} ok", flush=True)
                    break
                except HistoryError as exc:
                    print(f"{window.source} {window.start} tentativa {attempt}: {exc}", file=sys.stderr, flush=True)
                    time.sleep(QUOTA_WAIT_SECONDS * attempt)
            else:
                failed += 1
            time.sleep(PAUSE_SECONDS)
    print(f"fim: {failed} janelas com falha")
    return 1 if failed else 0


def incomplete_days(totals: dict[tuple[str, date], int]) -> list[tuple[date, str, int, int]]:
    """(dia, satélite, detecções, normal) dos dias em que faltou dado de um satélite.

    O normal é o dos dias em volta ou o que o outro satélite indica, o que for maior: numa falha
    longa, os dias em volta também estão ruins.
    """
    found = []
    days = _days()
    for satellite, other in zip(SATELLITES, reversed(SATELLITES)):
        pairs = [(totals.get((satellite, day), 0), totals.get((other, day), 0)) for day in days]
        ratio = median([mine / theirs for mine, theirs in pairs if mine and theirs] or [0])
        for index, day in enumerate(days):
            around = days[max(index - NEARBY_DAYS, 0) : index] + days[index + 1 : index + 1 + NEARBY_DAYS]
            nearby = median(totals.get((satellite, near), 0) for near in around) if around else 0
            count, theirs = pairs[index]
            typical = max(nearby, theirs * ratio)
            if count == 0 or count < typical * INCOMPLETE_BELOW:
                found.append((day, satellite, count, int(typical)))
    return sorted(found)


def aggregate() -> int:
    """Junta os dois satélites em ``cells.npz`` e guarda o total de cada um por dia."""
    todo = windows()
    missing = [window for window in todo if not window.path.exists()]
    if missing:
        raise HistoryError(f"faltam {len(missing)} janelas; rode o download antes")
    cells: dict[tuple[date, int], tuple[int, float]] = {}
    totals: Counter[tuple[str, date]] = Counter()
    invalid = 0
    for window in todo:
        found, bad = count_cells(gzip.decompress(window.path.read_bytes()).decode(), window)
        invalid += bad
        for key, (count, highest) in found.items():
            before, power = cells.get(key, (0, 0.0))
            cells[key] = (before + count, max(power, highest))
            totals[window.satellite, key[0]] += count
    keys = sorted(cells)
    np.savez_compressed(
        DATA / "cells.npz",
        start=np.array(START.isoformat()),
        day=np.array([(day - START).days for day, _ in keys], dtype=np.int16),
        cell=np.array([cell for _, cell in keys], dtype=np.int32),
        count=np.array([cells[key][0] for key in keys], dtype=np.int32),
        frp_max=np.array([cells[key][1] for key in keys], dtype=np.float32),
    )
    with (DATA / "daily_totals.csv").open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["day", *SATELLITES])
        for day in _days():
            writer.writerow([day, *(totals[satellite, day] for satellite in SATELLITES)])
    incomplete = incomplete_days(totals)
    with (DATA / "incomplete_days.csv").open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["day", "satellite", "detections", "typical"])
        writer.writerows(incomplete)
    print(f"{sum(totals.values())} detecções, {len(keys)} pares dia-quadrado, {invalid} linhas inválidas")
    print(f"dias incompletos: {len(incomplete)}")
    for day, satellite, count, typical in incomplete:
        print(f"  {day} {satellite}: {count}, o normal seria {typical}")
    if incomplete:
        print("Para tentar de novo, apague a janela desse dia em data/raw e rode download e aggregate.")
    return 0


def _days() -> list[date]:
    return [START + timedelta(days=offset) for offset in range((END - START).days + 1)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["download", "aggregate"])
    try:
        raise SystemExit({"download": download, "aggregate": aggregate}[parser.parse_args().command]())
    except HistoryError as exc:
        raise SystemExit(f"erro: {exc}") from None
