"""Leitor de GRIB2 só para o GFS: o vento a 10 m do site e os campos da previsão (``read_field``).

O arquivo diz o que contém, e aqui tudo é conferido: qualquer diferença do formato esperado
é falha, nunca um mapa de vento errado. Comparado com a biblioteca oficial (ecCodes) em
arquivos de dias e horas diferentes (DEC-029, DEC-039).
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import numpy as np

# Pontos por grau e o passo escrito no arquivo, em milionésimos de grau.
GRIDS = {1: 1_000_000, 2: 500_000, 4: 250_000}
# (categoria 2, vento): componente para leste e para norte.
EAST, NORTH = 2, 3


class GribError(ValueError):
    """O arquivo não tem o formato esperado."""


def _check(condition: bool, what: str) -> None:
    if not condition:
        raise GribError(f"GRIB2: {what}")


def _signed(data: bytes) -> int:
    """No GRIB2 o primeiro bit é o sinal; o resto, o valor."""
    value, sign = int.from_bytes(data, "big"), 1 << (8 * len(data) - 1)
    return sign - value if value & sign else value


class _Bits:
    """Inteiros de largura qualquer, um atrás do outro."""

    def __init__(self, data: bytes) -> None:
        self.bits = np.unpackbits(np.frombuffer(data, np.uint8))
        self.position = 0

    def read(self, widths: np.ndarray) -> np.ndarray:
        ends = self.position + np.cumsum(widths)
        starts = ends - widths
        _check(int(ends[-1]) <= len(self.bits), "dados cortados")
        values = np.zeros(len(widths), np.int64)
        for bit in range(int(widths.max())):
            more = widths > bit
            values[more] = (values[more] << 1) | self.bits[starts[more] + bit]
        # Cada bloco começa num byte inteiro.
        self.position = -(-int(ends[-1]) // 8) * 8
        return values


def _sections(message: bytes) -> dict[int, bytes]:
    sections: dict[int, bytes] = {}
    offset = 16
    while message[offset : offset + 4] != b"7777":
        _check(offset + 5 <= len(message), "seção cortada")
        length, number = struct.unpack_from(">IB", message, offset)
        _check(length >= 5 and offset + length <= len(message) and number not in sections, "seção inválida")
        sections[number] = message[offset : offset + length]
        offset += length
    _check(offset + 4 == len(message), "fim inesperado")
    _check({1, 3, 4, 5, 6, 7} <= sections.keys(), "seção ausente")
    return sections


def _valid_time(identification: bytes, product: bytes) -> tuple[datetime, datetime]:
    """Rodada do modelo e horário para o qual o vento vale."""
    run = datetime(*struct.unpack_from(">HBBBBB", identification, 12), tzinfo=timezone.utc)
    _check(product[17] == 1, "unidade de tempo inesperada")
    return run, run + timedelta(hours=struct.unpack_from(">I", product, 18)[0])


def _unpack(sections: dict[int, bytes]) -> np.ndarray:
    """[latitude, longitude], de 90 N a 90 S e de 0 a 360 L."""
    grid, packing = sections[3], sections[5]

    # Grade regular de 90 N a 90 S e de 0 a 360 L, linha por linha.
    longitudes, latitudes = struct.unpack_from(">II", grid, 30)
    per_degree, points = longitudes // 360, longitudes * latitudes
    _check(per_degree in GRIDS and (longitudes, latitudes) == (360 * per_degree, 180 * per_degree + 1), "grade inesperada")
    _check(len(grid) >= 72 and struct.unpack_from(">IBBH", grid, 6) == (points, 0, 0, 0), "grade inesperada")
    step = GRIDS[per_degree]
    corners = [_signed(grid[at : at + 4]) for at in (46, 50, 55, 59, 63, 67)]
    _check(corners == [90_000_000, 0, -90_000_000, 360_000_000 - step, step, step], "grade inesperada")
    _check(grid[71] == 0, "ordem dos pontos inesperada")
    # O bit 4 diria que o vento segue a grade; nesta grade daria no mesmo.

    # Empacotamento complexo com diferenças espaciais (modelo 5.3), sem pontos ausentes.
    _check(len(packing) >= 49 and struct.unpack_from(">IH", packing, 5) == (points, 3), "empacotamento inesperado")
    _check(sections[6][5] == 255 and packing[22] == 0, "pontos ausentes")
    reference = struct.unpack_from(">f", packing, 11)[0]
    binary, decimal = _signed(packing[15:17]), _signed(packing[17:19])
    group_bits = packing[19]
    groups, width_base, width_bits, length_base, length_step, last_length, length_bits, order, extra = (
        struct.unpack_from(">IBBIBIBBB", packing, 31)
    )
    _check(0 < groups <= points and order in (1, 2) and 0 < extra <= 4, "empacotamento inesperado")
    _check(max(group_bits, width_bits, length_bits) <= 32, "empacotamento inesperado")

    data = sections[7][5:]
    head = (order + 1) * extra
    _check(len(data) > head, "dados cortados")
    seeds = [_signed(data[at : at + extra]) for at in range(0, head, extra)]
    bits = _Bits(data[head:])
    bases = bits.read(np.full(groups, group_bits))
    widths = bits.read(np.full(groups, width_bits)) + width_base
    lengths = bits.read(np.full(groups, length_bits)) * length_step + length_base
    lengths[-1] = last_length
    _check(int(lengths.sum()) == points and int(widths.max()) <= 32, "grupos inesperados")
    differences = np.repeat(bases, lengths) + bits.read(np.repeat(widths, lengths)) + seeds[-1]
    _check(bits.position == len(bits.bits), "sobra de dados")

    # Desfaz as diferenças: os primeiros valores vêm inteiros, em ``seeds``.
    if order == 2:
        differences[1] = seeds[1] - seeds[0]
        differences[1:] = np.cumsum(differences[1:])
    differences[0] = seeds[0]
    with np.errstate(all="ignore"):
        values = (reference + np.cumsum(differences) * 2.0**binary) / 10.0**decimal
    _check(bool(np.isfinite(values).all()), "valor inválido")
    return values.reshape(latitudes, longitudes)


def _read_message(message: bytes, component: int) -> tuple[np.ndarray, datetime, datetime]:
    sections = _sections(message)
    product = sections[4]
    _check(len(product) >= 34 and struct.unpack_from(">H", product, 7)[0] == 0, "produto inesperado")
    _check((product[9], product[10]) == (2, component), "variável inesperada")
    _check(product[22] == 103 and _signed(product[23:24]) == 0, "altura inesperada")
    _check(struct.unpack_from(">I", product, 24)[0] == 10, "altura inesperada")
    run, valid = _valid_time(sections[1], product)
    return _unpack(sections), run, valid


# Códigos do formato GRIB2: superfície (tabela 4.5) e resumo do intervalo (tabela 4.10).
GROUND, WHOLE_ATMOSPHERE = 1, 10
MEAN, TOTAL = 0, 1


@dataclass(frozen=True)
class Field:
    """O que o arquivo tem de dizer sobre o campo. ``height`` em metros; sem ela, vale ``surface``.

    ``over``: como o valor resume um intervalo (média ou acumulado); nada, se for de um instante."""

    category: int
    number: int
    height: int | None
    surface: int = GROUND
    over: int | None = None


TEMPERATURE = Field(0, 0, 2)  # K
HUMIDITY = Field(1, 1, 2)  # %
WIND_EAST, WIND_NORTH = Field(2, EAST, 10), Field(2, NORTH, 10)  # m/s
RAIN = Field(1, 8, None, over=TOTAL)  # mm no intervalo
CLOUDS = Field(6, 1, None, WHOLE_ATMOSPHERE, over=MEAN)  # % do céu, média no intervalo


def read_field(message: bytes, field: Field) -> tuple[np.ndarray, datetime, datetime, datetime]:
    """Valores, rodada do modelo e o intervalo a que se referem (início e fim iguais num instante)."""
    try:
        _check(message[:4] == b"GRIB" and message[6:8] == b"\x00\x02", "início inesperado")
        _check(struct.unpack_from(">Q", message, 8)[0] == len(message), "arquivo cortado")
        sections = _sections(message)
        product = sections[4]
        _check(struct.unpack_from(">H", product, 7)[0] == (0 if field.over is None else 8), "produto inesperado")
        _check((product[9], product[10]) == (field.category, field.number), "variável inesperada")
        if field.height is None:
            _check(product[22] == field.surface, "altura inesperada")
        else:
            _check(product[22] == 103 and product[23] == 0, "altura inesperada")
            _check(struct.unpack_from(">I", product, 24)[0] == field.height, "altura inesperada")
        run, start = _valid_time(sections[1], product)
        end = start
        if field.over is not None:
            end = datetime(*struct.unpack_from(">HBBBBB", product, 34), tzinfo=timezone.utc)
            _check(product[41] == 1 and product[46] == field.over, "intervalo inesperado")
        return _unpack(sections), run, start, end
    except (struct.error, IndexError, ValueError, OverflowError) as exc:
        raise exc if isinstance(exc, GribError) else GribError("GRIB2: formato inesperado") from exc


def read_wind(data: bytes) -> tuple[np.ndarray, np.ndarray, datetime, datetime]:
    """Vento para leste e para norte (m/s), a rodada do modelo e o horário a que se refere."""
    parts, offset = [], 0
    try:
        for component in (EAST, NORTH):
            _check(data[offset : offset + 4] == b"GRIB" and data[offset + 6 : offset + 8] == b"\x00\x02", "início inesperado")
            length = struct.unpack_from(">Q", data, offset + 8)[0]
            _check(offset + length <= len(data), "arquivo cortado")
            parts.append(_read_message(data[offset : offset + length], component))
            offset += length
        _check(offset == len(data), "sobra de dados")
    except (struct.error, IndexError, ValueError, OverflowError) as exc:
        raise exc if isinstance(exc, GribError) else GribError("GRIB2: formato inesperado") from exc
    (east, *times), (north, *other_times) = parts
    _check(times == other_times, "horários diferentes")
    return east, north, times[0], times[1]
