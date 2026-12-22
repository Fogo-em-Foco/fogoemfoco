from __future__ import annotations

import asyncio

import pytest

from app.cache import TtlCache


def test_concurrent_failures_share_one_fetch() -> None:
    """Com a fonte fora do ar, quem espera não refaz a consulta em fila."""
    calls = 0

    async def failing():
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.01)
        raise RuntimeError("fora do ar")

    async def run():
        cache = TtlCache(60, failure_ttl_seconds=30)
        return await asyncio.gather(*(cache.get_or_create("k", failing) for _ in range(5)), return_exceptions=True)

    assert [str(result) for result in asyncio.run(run())] == ["fora do ar"] * 5
    assert calls == 1


def test_failure_is_retried_after_its_ttl() -> None:
    async def failing():
        raise RuntimeError("fora do ar")

    async def ok():
        return 1

    async def run():
        cache = TtlCache(60, failure_ttl_seconds=0.01)
        with pytest.raises(RuntimeError):
            await cache.get_or_create("k", failing)
        await asyncio.sleep(0.02)
        return await cache.get_or_create("k", ok)

    assert asyncio.run(run()) == 1


def test_set_drops_expired_entries() -> None:
    cache = TtlCache(-1)
    cache.set("old", 1)
    cache.set("new", 2)
    assert set(cache._data) == {"new"}
