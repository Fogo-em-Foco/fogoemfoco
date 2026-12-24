"""Tempo de cada etapa de uma resposta, no cabeçalho padrão ``Server-Timing``.

O navegador mostra em Network > Timing. Só nomes de etapas e durações, nunca dados ou endereços.
"""
from __future__ import annotations

import time


class Timings:
    def __init__(self) -> None:
        self._last = time.perf_counter()
        self.laps: list[tuple[str, float]] = []

    def lap(self, name: str) -> None:
        """Fecha a etapa que acabou de terminar: conta desde a anterior."""
        now = time.perf_counter()
        self.laps.append((name, (now - self._last) * 1000))
        self._last = now

    def header(self) -> str:
        return ", ".join(f"{name};dur={duration:.0f}" for name, duration in self.laps)
