"""Vento a 10 m do modelo GFS, da NOAA, para uma hora UTC.

Só o arquivo de 0,25 grau existe de hora em hora (o de 1 grau é de 3 em 3). Dele, baixamos só
o pedaço do vento, ~2 MB que o índice ao lado aponta, e a página recebe um ponto por grau.
"""
from __future__ import annotations

import asyncio
import base64
import gzip
import json
from datetime import datetime, timedelta, timezone

import httpx
import numpy as np

from .config import (
    GFS_DEADLINE_SECONDS,
    GFS_MAX_BYTES,
    GFS_PUBLISH_DELAY_HOURS,
    GFS_RUNS_TRIED,
    GFS_TIMEOUT_SECONDS,
    GFS_URL,
)
from .gfs import GribError, read_wind

# Um byte por valor: passos de 0,7 m/s chegam a 89 m/s, acima do que o modelo dá a 10 m.
STEP = 0.7
MAX_SPEED = 127 * STEP


class WindError(RuntimeError):
    """A NOAA falhou, não tem o horário ou respondeu algo inesperado."""


class _Missing(WindError):
    """Este arquivo não existe (ainda): vale tentar a rodada anterior."""


async def fetch_wind(time: datetime) -> bytes:
    """O vento em ``time``, da rodada mais nova que já deve estar publicada."""
    newest = min(time, datetime.now(timezone.utc) - timedelta(hours=GFS_PUBLISH_DELAY_HOURS))
    run = newest.replace(hour=newest.hour // 6 * 6, minute=0, second=0, microsecond=0)
    try:
        async with asyncio.timeout(GFS_DEADLINE_SECONDS):
            async with httpx.AsyncClient(timeout=GFS_TIMEOUT_SECONDS, follow_redirects=False) as client:
                for _ in range(GFS_RUNS_TRIED):
                    try:
                        data = await _download(client, run, time)
                    except _Missing:
                        run -= timedelta(hours=6)
                        continue
                    return await asyncio.to_thread(encode, data, run, time)
    except TimeoutError as exc:
        raise WindError("NOAA: prazo esgotado") from exc
    except httpx.HTTPError as exc:
        raise WindError(f"NOAA: {exc.__class__.__name__}") from exc
    raise WindError("NOAA: sem arquivo para o horário")


async def _download(client: httpx.AsyncClient, run: datetime, time: datetime) -> bytes:
    ahead = int((time - run) / timedelta(hours=1))
    url = f"{GFS_URL}/gfs.{run:%Y%m%d}/{run:%H}/atmos/gfs.t{run:%H}z.pgrb2.0p25.f{ahead:03d}"
    first, last = find_wind((await _get(client, f"{url}.idx", 200)).decode("ascii", "replace"))
    data = await _get(client, url, 206, {"Range": f"bytes={first}-{last}"})
    if len(data) != last - first + 1:
        raise WindError("NOAA: resposta incompleta")
    return data


async def _get(client: httpx.AsyncClient, url: str, expected: int, headers: dict[str, str] | None = None) -> bytes:
    async with client.stream("GET", url, headers=headers) as response:
        if response.status_code == 404:
            raise _Missing("NOAA: arquivo ausente")
        # Sem o 206, viria o arquivo inteiro, de 500 MB: nem começa a ler.
        if response.status_code != expected:
            raise WindError(f"NOAA respondeu {response.status_code}")
        body = bytearray()
        async for chunk in response.aiter_bytes():
            body += chunk
            if len(body) > GFS_MAX_BYTES:
                raise WindError("NOAA: resposta grande demais")
        return bytes(body)


def find_wind(index: str) -> tuple[int, int]:
    """Primeiro e último byte das duas componentes, que o GFS publica juntas."""
    lines = [line.split(":") for line in index.splitlines()]
    try:
        names = [(fields[3], fields[4]) for fields in lines]
        at = names.index(("UGRD", "10 m above ground"))
        if names[at + 1] != ("VGRD", "10 m above ground"):
            raise ValueError
        first, last = int(lines[at][1]), int(lines[at + 2][1]) - 1
        if not 0 < last - first < GFS_MAX_BYTES:
            raise ValueError
    except (ValueError, IndexError) as exc:
        raise WindError("NOAA: índice inesperado") from exc
    return first, last


def encode(data: bytes, run: datetime, time: datetime) -> bytes:
    """JSON com as duas componentes em bytes: de 90 N a 90 S, de 0 a 359 L, grau a grau."""
    try:
        east, north, file_run, valid = read_wind(data)
    except GribError as exc:
        raise WindError(str(exc)) from exc
    # O horário que a tela mostra é o escrito no arquivo, e precisa ser o pedido.
    if (file_run, valid) != (run, time):
        raise WindError("NOAA: horário inesperado")
    every = east.shape[1] // 360
    wind = np.stack([east, north])[:, ::every, ::every]
    if np.abs(wind).max() > MAX_SPEED:
        raise WindError("NOAA: velocidade impossível")
    body = {
        "time": valid.isoformat().replace("+00:00", "Z"),
        "run": file_run.isoformat().replace("+00:00", "Z"),
        "source": "NOAA GFS",
        "step": STEP,
        "wind": base64.b64encode(np.round(wind / STEP).astype(np.int8).tobytes()).decode(),
    }
    return gzip.compress(json.dumps(body, separators=(",", ":")).encode(), compresslevel=6)
