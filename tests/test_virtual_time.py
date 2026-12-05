"""The virtual clock is test infrastructure; if it lies, every timing test lies. Test it too."""

from __future__ import annotations

import asyncio
import time

import pytest

from virtual_time import run_virtual


def test_sleep_advances_virtual_time_exactly_and_instantly() -> None:
    async def body() -> float:
        await asyncio.sleep(5)
        await asyncio.sleep(0.25)
        return asyncio.get_running_loop().time()

    began = time.perf_counter()
    now, _ = run_virtual(body())
    assert now == 5.25
    assert time.perf_counter() - began < 1


def test_concurrent_sleepers_wake_in_order_at_their_own_times() -> None:
    woke: list[tuple[str, float]] = []

    async def sleeper(name: str, seconds: float) -> None:
        await asyncio.sleep(seconds)
        woke.append((name, asyncio.get_running_loop().time()))

    async def body() -> None:
        await asyncio.gather(sleeper("c", 3), sleeper("a", 1), sleeper("b", 2))

    run_virtual(body())
    assert woke == [("a", 1.0), ("b", 2.0), ("c", 3.0)]


def test_stall_moves_time_without_running_anything_else() -> None:
    async def body() -> list[float]:
        loop = asyncio.get_running_loop()
        stamps: list[float] = []
        loop.call_later(1, lambda: stamps.append(loop.time()))
        loop.stall(3)  # blocked for 3s: the 1s timer can only fire afterwards
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        return stamps

    stamps, _ = run_virtual(body())
    assert stamps == [3.0]


def test_deadlock_is_reported_not_hung() -> None:
    async def body() -> None:
        await asyncio.get_running_loop().create_future()  # never resolved

    with pytest.raises(RuntimeError, match="deadlock"):
        run_virtual(body())
