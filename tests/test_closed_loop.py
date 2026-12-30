from __future__ import annotations

import asyncio

import pytest

from perfsurge.engine.closed_loop import run_per_vu_iterations
from virtual_time import run_virtual


def test_each_user_runs_its_iterations_back_to_back() -> None:
    started: list[float] = []

    async def body() -> float:
        loop = asyncio.get_running_loop()

        async def work() -> None:
            started.append(loop.time())
            await asyncio.sleep(0.5)

        r = await run_per_vu_iterations(2, 3, work)
        assert (r.completed, r.failed, r.dropped) == (6, 0, 0)
        assert r.latency_us.min == r.latency_us.max == 500_000
        return loop.time()

    finished_at, _ = run_virtual(body())
    assert sorted(started) == [0, 0, 0.5, 0.5, 1.0, 1.0]  # 2 users in parallel, 3 rounds each
    assert finished_at == 1.5


def test_slow_system_gets_less_load_closed_model() -> None:
    # Latency is from the *actual* start: a slow iteration delays the next one instead of
    # showing up as queueing time. This is the closed model's known blind spot (ADR-0003).
    async def work() -> None:
        await asyncio.sleep(2)

    r, _ = run_virtual(run_per_vu_iterations(1, 3, work))
    assert r.latency_us.max == 2_000_000


def test_failures_are_counted_and_the_user_keeps_going() -> None:
    calls = 0

    async def work() -> None:
        nonlocal calls
        calls += 1
        if calls % 2:
            raise RuntimeError

    r, _ = run_virtual(run_per_vu_iterations(1, 4, work))
    assert (r.completed, r.failed, r.latency_us.count) == (2, 2, 2)


@pytest.mark.parametrize(("vus", "iterations"), [(0, 1), (1, 0)])
def test_rejects_non_positive(vus: int, iterations: int) -> None:
    async def work() -> None: ...

    with pytest.raises(ValueError, match=">= 1"):
        run_virtual(run_per_vu_iterations(vus, iterations, work))
