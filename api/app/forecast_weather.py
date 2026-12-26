"""O tempo previsto pela NOAA (GFS, 0,5 grau) para um dia, resumido em cada hexágono.

Para o dia D+1 usamos a rodada das 18:00 UTC do dia D, publicada antes de D+1 começar. O mesmo
código serve ao treino (``ml/weather.py``) e à previsão diária.
"""
from __future__ import annotations

import struct
from datetime import date, datetime, timedelta, timezone

import numpy as np

from .gfs import CLOUDS, HUMIDITY, RAIN, TEMPERATURE, WIND_EAST, WIND_NORTH, read_field

RUN_HOUR = 18
STEPS = (12, 18, 24, 30)  # 06, 12, 18 e 24 h UTC do dia seguinte à rodada; chuva e nuvens são das 6 h anteriores
FIELDS = (
    "TMP:2 m above ground:{end} hour fcst",
    "RH:2 m above ground:{end} hour fcst",
    "UGRD:10 m above ground:{end} hour fcst",
    "VGRD:10 m above ground:{end} hour fcst",
    "APCP:surface:{start}-{end} hour acc fcst",
    "TCDC:entire atmosphere:{start}-{end} hour ave fcst",
)
READERS = (TEMPERATURE, HUMIDITY, WIND_EAST, WIND_NORTH, RAIN, CLOUDS)  # na ordem de FIELDS
POINTS_PER_DEGREE = 2


class WeatherError(RuntimeError):
    pass


def steps(lead: int = 1) -> tuple[int, ...]:
    """As horas da rodada do dia D que cobrem o dia D + ``lead``."""
    return tuple(step + 24 * (lead - 1) for step in STEPS)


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


def split(data: bytes) -> list[bytes]:
    messages, at = [], 0
    while at < len(data):
        length = struct.unpack_from(">Q", data, at + 8)[0]
        if length < 16:
            raise WeatherError("arquivo inesperado")
        messages.append(data[at : at + length])
        at += length
    return messages


def summarize(data: bytes, run: date, lead: int = 1) -> np.ndarray:
    """[campo, latitude, longitude] do dia previsto: temperatura máxima (°C), umidade mínima (%),
    vento máximo (m/s), chuva total (mm) e nuvens (%: média, maior e menor), a partir de quatro horários."""
    start = datetime(run.year, run.month, run.day, RUN_HOUR, tzinfo=timezone.utc)
    messages = split(data)
    if len(messages) != len(STEPS) * len(READERS):
        raise WeatherError(f"{run}: número de campos inesperado")
    hours = []
    for position, message in enumerate(messages):
        step, reader = steps(lead)[position // len(READERS)], READERS[position % len(READERS)]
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


def weather_of(data: bytes, run: date, latitude: np.ndarray, longitude: np.ndarray, lead: int = 1) -> np.ndarray:
    """[campo, ponto], na ordem de ``DAILY + CLOUDY``.

    Com 2 casas, que é como o banco guarda: assim o modelo aprende com os mesmos números que vai receber."""
    return np.round(at_points(summarize(data, run, lead), latitude, longitude).astype(np.float64), 2).astype(np.float32)
