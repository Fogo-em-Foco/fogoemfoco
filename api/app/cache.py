"""Cache em memória com TTL. Sem Redis, sem banco: uma instância, um processo."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any


@dataclass
class Entry:
    value: Any
    expires_at: float


class TtlCache:
    def __init__(self, ttl_seconds: float, failure_ttl_seconds: float = 0) -> None:
        self.ttl = ttl_seconds
        self.failure_ttl = failure_ttl_seconds
        self._failures: dict[str, Entry] = {}
        self._data: dict[str, Entry] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def _lock(self, key: str) -> asyncio.Lock:
        return self._locks.setdefault(key, asyncio.Lock())

    def get(self, key: str) -> Any | None:
        entry = self._data.get(key)
        if entry is None or entry.expires_at < time.monotonic():
            self._data.pop(key, None)
            return None
        return entry.value

    def set(self, key: str, value: Any) -> None:
        now = time.monotonic()
        self._data = {k: entry for k, entry in self._data.items() if entry.expires_at >= now}
        self._data[key] = Entry(value=value, expires_at=time.monotonic() + self.ttl)

    async def get_or_create(self, key: str, factory) -> Any:
        """Evita que várias requisições simultâneas busquem a mesma janela na fonte."""
        cached = self.get(key)
        if cached is not None:
            return cached
        async with self._lock(key):
            cached = self.get(key)
            if cached is not None:
                return cached
            # Quem esperava a tentativa que acabou de falhar recebe a mesma falha.
            failure = self._failures.get(key)
            if failure is not None and failure.expires_at > time.monotonic():
                raise failure.value.with_traceback(None)
            try:
                value = await factory()
            except Exception as exc:
                self._failures[key] = Entry(value=exc, expires_at=time.monotonic() + self.failure_ttl)
                raise
            self._failures.pop(key, None)
            self.set(key, value)
            return value
