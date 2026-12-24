"""A versão definitiva (SP) e a de tempo quase real (NRT) contam a mesma coisa?

O estudo treina quase só com SP, e o site usa NRT. Só o NOAA-21 tem as duas para os mesmos
dias; no NOAA-20 uma termina onde a outra começa. Uso e cota: os mesmos de ``history.py``.

    uv run python compare_versions.py
"""
from __future__ import annotations

import gzip
from datetime import date

import httpx

import history
from history import Window, count_cells

STARTS = [
    date(2024, 12, 10), date(2025, 6, 10), date(2025, 8, 10), date(2026, 3, 10),
    date(2026, 6, 10), date(2026, 9, 10), date(2026, 9, 25),
]  # fmt: skip


def compare(final: dict, near: dict) -> dict[str, float]:
    """Cada lado: (dia, quadrado) -> (detecções, maior FRP)."""
    both = final.keys() & near.keys()
    strong = [key for key, (count, _) in final.items() if count >= 3]
    return {
        "sp": sum(count for count, _ in final.values()),
        "nrt": sum(count for count, _ in near.values()),
        "same_cells": len(both) / len(final.keys() | near.keys()),
        "strong_kept": sum(key in near for key in strong) / len(strong),
    }


def main() -> None:
    history.DATA = history.DATA / "compare"
    with httpx.Client(base_url=history.BASE_URL, timeout=120) as client:
        print("| Início | Detecções SP | Detecções NRT | Quadrados iguais | Com 3+ detecções, também no NRT |")
        print("|---|---:|---:|---:|---:|")
        for start in STARTS:
            sides = []
            for version in ("SP", "NRT"):
                window = Window("N21", f"VIIRS_NOAA21_{version}", start, 5)
                if not window.path.exists():
                    history.fetch(client, history.map_key(), window)
                sides.append(count_cells(gzip.decompress(window.path.read_bytes()).decode(), window)[0])
            r = compare(*sides)
            print(f"| {start} | {r['sp']} | {r['nrt']} | {r['same_cells']:.2%} | {r['strong_kept']:.2%} |")


if __name__ == "__main__":
    try:
        main()
    except history.HistoryError as exc:
        raise SystemExit(f"erro: {exc}") from None
