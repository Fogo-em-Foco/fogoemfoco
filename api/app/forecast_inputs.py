"""As entradas do modelo de previsão de detecções (V4), iguais no treino (``ml/``) e no servidor.

Tudo por hexágono H3 de resolução 4: 1.770 km² em média, de uns 900 a 2.100, sem encolher em direção
aos polos. No fim do dia UTC ``d``, as entradas descrevem o passado e o tempo previsto para ``d+1``.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import h3.api.basic_int as h3
import numpy as np

RESOLUTION = 4
CAP = 60  # "faz 60 dias ou mais"
RINGS = 2

FEATURES = [
    "active_1", "active_3", "active_7", "active_14", "active_30",
    "count_1", "count_7", "count_30", "frp_1", "frp_7",
    "near_1", "near_3", "near_7", "around_7", "days_since",
    "latitude", "longitude", "season_sin", "season_cos", "season_sin_lat", "season_cos_lat",
]  # fmt: skip
WEATHER = ["temperature_next", "humidity_next", "wind_next", "rain_next", "rain_7", "rain_30", "dry_days"]
HISTORY = ["often_60", "often_always", "dry_air_next", "temperature_7", "humidity_7"]
CLOUDS = ["cloud_next", "cloud_next_max", "cloud_next_min", "cloud_today", "cloud_7"]
NAMES = [*FEATURES, *WEATHER, *CLOUDS, *HISTORY]
# As entradas que falam do dia previsto; as outras falam do passado.
TARGET = ["temperature_next", "humidity_next", "wind_next", "rain_next", "cloud_next", "cloud_next_max", "cloud_next_min", "dry_air_next"]
WET_DAY = 1.0  # mm
DRY_CAP = 60
DAILY = ("temperature", "humidity", "wind", "rain")
CLOUDY = ("cloud_mean", "cloud_max", "cloud_min")


def hex_of(latitude: float, longitude: float) -> int:
    return h3.latlng_to_cell(latitude, longitude, RESOLUTION)


@dataclass
class Hexes:
    """Tudo por [dia, hexágono], só nos hexágonos estudados."""

    start: date
    cells: np.ndarray
    latitude: np.ndarray
    longitude: np.ndarray
    active: np.ndarray
    sums: dict[str, np.ndarray]  # somas acumuladas: a janela [d-n+1, d] é soma[d+1] - soma[d-n+1]
    frp: np.ndarray
    since: np.ndarray
    # Dias ativos antes de ``start``, quando a tabela não começa no primeiro dia conhecido (no servidor).
    earlier: np.ndarray | int = 0
    earlier_days: int = 0

    def index(self, day: date) -> int:
        return (day - self.start).days

    def window(self, name: str, d: int, n: int) -> np.ndarray:
        return self.sums[name][d + 1] - self.sums[name][max(d + 1 - n, 0)]


def neighbours(cells: np.ndarray, universe: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Posição em ``universe`` dos vizinhos de cada hexágono: anel 1, e anéis 1 e 2 juntos.

    Vizinho que nunca teve detecção, ou que não existe (pentágonos), aponta para depois do fim.
    """
    position = {int(cell): index for index, cell in enumerate(universe)}
    empty = len(universe)
    near = np.full((len(cells), 6), empty)
    around = np.full((len(cells), 18), empty)
    for row, cell in enumerate(cells.tolist()):
        for table, rings in ((near, 1), (around, RINGS)):
            others = [position.get(other, empty) for other in h3.grid_disk(cell, rings) if other != cell]
            table[row, : len(others)] = others
    return near, around


def build(start: date, days: int, day: np.ndarray, cell: np.ndarray, count: np.ndarray, frp: np.ndarray, cells: np.ndarray) -> Hexes:
    """Só os hexágonos de ``cells``, em ordem. Os outros contam apenas como vizinhos.

    Uma linha por dia e hexágono, já com os dois satélites somados: linhas repetidas não se somam aqui."""
    universe = np.union1d(cell, cells)
    where, studied = np.searchsorted(universe, cell), np.searchsorted(universe, cells)
    full = np.zeros((days, len(universe) + 1), np.uint8)  # a última coluna, sempre zero, é o vizinho ausente
    full[day, where] = 1
    active = full[:, studied]
    near_of, around_of = neighbours(cells, universe)
    near, around = (np.empty((days, len(cells)), np.uint8) for _ in range(2))
    for d in range(days):
        near[d] = full[d][near_of].sum(axis=1)
        around[d] = full[d][around_of].sum(axis=1)

    position = np.full(len(universe), -1)
    position[studied] = np.arange(len(studied))
    inside = position[where] >= 0
    counts, power = (np.zeros((days, len(cells)), np.float32) for _ in range(2))
    counts[day[inside], position[where[inside]]] = np.log1p(count[inside])
    power[day[inside], position[where[inside]]] = np.log1p(frp[inside])

    since = np.empty((days, len(cells)), np.uint8)
    last = np.full(len(cells), CAP, np.uint8)
    for d in range(days):
        last = np.where(active[d] == 1, 0, np.minimum(last + 1, CAP)).astype(np.uint8)
        since[d] = last

    def cumulative(name: str, values: np.ndarray) -> np.ndarray:
        # Só "count" tem casas decimais. Em 32 bits, o resto do arredondamento dependeria de quantos dias
        # a tabela tem, e o servidor (61 dias) discordaria do treino (700) em alguns hexágonos.
        total = np.zeros((days + 1, values.shape[1]), np.float64 if name == "count" else np.float32)
        np.cumsum(values, axis=0, dtype=total.dtype, out=total[1:])
        return total

    sums = {name: cumulative(name, v) for name, v in {"active": active, "count": counts, "near": near, "around": around}.items()}
    centre = np.array([h3.cell_to_latlng(int(c)) for c in cells], dtype=np.float64).reshape(-1, 2)
    return Hexes(start, cells, centre[:, 0], centre[:, 1], active, sums, power, since)


def features(grid: Hexes, d: int) -> np.ndarray:
    """[hexágono, entrada] no fim do dia ``d``. Nada aqui pode olhar para depois de ``d``."""
    angle = 2 * np.pi * (grid.start + timedelta(days=d + 1)).timetuple().tm_yday / 365.25
    ones = np.ones(len(grid.cells))
    columns = [
        *(grid.window("active", d, n) for n in (1, 3, 7, 14, 30)),
        *(grid.window("count", d, n) for n in (1, 7, 30)),
        grid.frp[d],
        grid.frp[max(d - 6, 0) : d + 1].max(axis=0),
        *(grid.window("near", d, n) for n in (1, 3, 7)),
        grid.window("around", d, 7),
        grid.since[d],
        grid.latitude,
        grid.longitude,
        np.sin(angle) * ones,
        np.cos(angle) * ones,
        np.sin(angle) * grid.latitude,
        np.cos(angle) * grid.latitude,
    ]
    return np.stack(columns, axis=1).astype(np.float32)


class Weather:
    """[dia, hexágono]. A linha d vem da rodada do dia d e fala do dia d+1."""

    def __init__(self, start: date, values: dict[str, np.ndarray]) -> None:
        self.start, self.values = start, values
        rain = values["rain"]
        self.rain = np.zeros((len(rain) + 1, rain.shape[1]), np.float64)  # 64 bits: ver ``build``
        np.cumsum(rain, axis=0, dtype=np.float64, out=self.rain[1:])
        self.dry = np.empty(rain.shape, np.uint8)
        last = np.full(rain.shape[1], DRY_CAP, np.uint8)
        for d, today in enumerate(rain):
            last = np.where(today >= WET_DAY, 0, np.minimum(last + 1, DRY_CAP)).astype(np.uint8)
            self.dry[d] = last

    def features(self, d: int) -> np.ndarray:
        """No fim do dia ``d``: a previsão para d+1 e a chuva prevista, na véspera de cada um, até d.

        A linha d-1 fala do dia d; por isso o passado para nela. "Dias sem chuva" começa em 60, então
        nas primeiras semanas quer dizer "nenhuma chuva vista ainda"."""
        if d < 1:
            raise ValueError("não há previsão anterior ao primeiro dia")
        return np.stack(
            [
                *(self.values[name][d] for name in DAILY),
                self.rain[d] - self.rain[max(d - 7, 0)],
                self.rain[d] - self.rain[max(d - 30, 0)],
                self.dry[d - 1],
            ],
            axis=1,
        ).astype(np.float32)


def dry_air(temperature: np.ndarray, humidity: np.ndarray) -> np.ndarray:
    """Déficit de pressão de vapor (kPa): quanta água o ar ainda aceita. Fórmula de Tetens."""
    return 0.6108 * np.exp(17.27 * temperature / (temperature + 237.3)) * (1 - humidity / 100)


def history(grid: Hexes, weather: Weather, d: int) -> np.ndarray:
    """Nada depois de ``d``, a não ser a previsão já emitida para d+1, que está na linha ``d`` do clima."""
    temperature, humidity = weather.values["temperature"], weather.values["humidity"]
    return np.stack(
        [
            grid.window("active", d, 60) / min(60, d + 1),
            (grid.window("active", d, d + 1) + grid.earlier) / (d + 1 + grid.earlier_days),
            dry_air(temperature[d], humidity[d]),
            temperature[max(d - 7, 0) : d].mean(axis=0),
            humidity[max(d - 7, 0) : d].mean(axis=0),
        ],
        axis=1,
    ).astype(np.float32)


def clouds(weather: Weather, d: int) -> np.ndarray:
    """Céu previsto para d+1, e o que se previa, na véspera, para hoje e para a última semana."""
    mean = weather.values["cloud_mean"]
    tomorrow = [mean[d], weather.values["cloud_max"][d], weather.values["cloud_min"][d]]
    return np.stack([*tomorrow, mean[d - 1], mean[max(d - 7, 0) : d].mean(axis=0)], axis=1).astype(np.float32)


def inputs(grid: Hexes, weather: Weather, d: int) -> np.ndarray:
    """[hexágono, entrada], na ordem de ``NAMES``."""
    return np.concatenate([features(grid, d), weather.features(d), clouds(weather, d), history(grid, weather, d)], axis=1)


def inputs_ahead(grid: Hexes, weather: Weather, d: int, target: dict[str, np.ndarray]) -> np.ndarray:
    """As entradas do dia ``d`` para prever um dia depois de ``d+1``.

    ``target`` é o tempo do dia previsto, por campo, na rodada do próprio dia ``d``. O passado não muda."""
    x = inputs(grid, weather, d)
    values = [target[name] for name in DAILY + CLOUDY] + [dry_air(target["temperature"], target["humidity"])]
    x[:, [NAMES.index(name) for name in TARGET]] = np.stack(values, axis=1)
    return x
