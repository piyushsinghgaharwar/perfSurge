from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

import pytest

from perfsurge.engine import OpenLoopResult, RateStage, arrival_times, run_open_loop
from perfsurge.engine.open_loop import _elapsed_us
from virtual_time import run_virtual

MS = 1_000  # microseconds per millisecond


def every(interval: float, n: int) -> list[float]:
    return [interval * (k + 1) for k in range(n)]


Work = Callable[[], Awaitable[object]]


def sleeper(seconds: float) -> Work:
    async def work() -> None:
        await asyncio.sleep(seconds)

    return work


def run(due: list[float], work: Work, max_in_flight: int = 1000) -> OpenLoopResult:
    result, _ = run_virtual(run_open_loop(due, work, max_in_flight=max_in_flight))
    return result


def test_healthy_system_latency_is_the_service_time() -> None:
    r = run(every(0.1, 10), sleeper(0.05))
    assert (r.completed, r.failed, r.dropped) == (10, 0, 0)
    assert r.latency_us.min == r.latency_us.max == 50 * MS
    assert r.start_lag_us.max == 0


def test_iterations_overlap_instead_of_waiting_for_each_other() -> None:
    # Open model: 10 arrivals 0.1s apart, each taking 1s. A closed loop would need 10s.
    async def body() -> tuple[OpenLoopResult, float]:
        r = await run_open_loop(every(0.1, 10), sleeper(1.0), max_in_flight=100)
        return r, asyncio.get_running_loop().time()

    (r, finished_at), _ = run_virtual(body())
    assert r.completed == 10
    assert finished_at == pytest.approx(2.0)  # last starts at 1.0, ends at 2.0
    assert r.latency_us.max == 1000 * MS


def test_generator_stall_is_charged_to_latency_not_hidden() -> None:
    # The heart of ADR-0003. The generator's loop is blocked from t=0.25 to t=0.55, so arrivals
    # due at 0.3, 0.4 and 0.5 start late, at 0.55. Their latency must include that wait.
    async def body() -> OpenLoopResult:
        loop = asyncio.get_running_loop()
        loop.call_at(0.25, loop.stall, 0.3)
        return await run_open_loop(every(0.1, 8), sleeper(0.01), max_in_flight=100)

    r, _ = run_virtual(body())
    assert r.completed == 8
    assert r.latency_us.max == pytest.approx((0.25 + 0.01) * 1e6, abs=1)  # due 0.3, done 0.56
    assert r.start_lag_us.max == pytest.approx(0.25 * 1e6, abs=1)
    # Sorted latencies: five on time at 10ms, then 60, 160 and 260ms (due 0.5, 0.4, 0.3).
    assert r.latency_us.percentile(62.5) == pytest.approx(10 * MS, rel=0.001)
    assert r.latency_us.percentile(75) == pytest.approx(60 * MS, rel=0.001)
    assert r.latency_us.percentile(87.5) == pytest.approx(160 * MS, rel=0.001)


def test_server_stall_shows_full_queueing_delay() -> None:
    # The server freezes from t=0.5 to t=1.0: anything started then completes at 1.0.
    async def work() -> None:
        loop = asyncio.get_running_loop()
        now = loop.time()
        await asyncio.sleep((1.0 - now) if 0.5 <= now < 1.0 else 0.01)

    r = run(every(0.1, 15), work)
    assert r.completed == 15
    assert r.latency_us.max == pytest.approx(500 * MS, abs=1)  # due at 0.5, done at 1.0
    assert r.latency_us.min == 10 * MS


def test_concurrency_cap_drops_and_counts_rather_than_queueing() -> None:
    r = run(every(0.1, 10), sleeper(1.0), max_in_flight=5)
    assert (r.completed, r.dropped) == (5, 5)
    assert r.latency_us.max == 1000 * MS  # nothing waited in a queue


def test_slots_are_reused_once_work_finishes() -> None:
    r = run(every(0.1, 10), sleeper(0.15), max_in_flight=2)
    assert (r.completed, r.dropped) == (10, 0)


def test_failures_are_counted_and_kept_out_of_latency() -> None:
    calls = 0

    async def flaky() -> None:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.02)
        if calls % 2:
            raise ConnectionError("boom")

    r = run(every(0.1, 10), flaky)
    assert (r.completed, r.failed) == (5, 5)
    assert r.latency_us.count == 5
    assert r.start_lag_us.count == 10  # every started iteration is measured for lag


def test_failure_frees_its_slot() -> None:
    async def fail() -> None:
        raise ValueError

    r = run(every(0.1, 5), fail, max_in_flight=1)
    assert (r.failed, r.dropped) == (5, 0)


def test_cancelling_the_run_cancels_in_flight_work() -> None:
    cancelled = 0

    async def slow() -> None:
        nonlocal cancelled
        try:
            await asyncio.sleep(100)
        except asyncio.CancelledError:
            cancelled += 1
            raise

    async def body() -> None:
        task = asyncio.create_task(run_open_loop(every(0.1, 5), slow, max_in_flight=10))
        await asyncio.sleep(1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    run_virtual(body())
    assert cancelled == 5


def test_due_times_are_relative_to_the_start_of_the_run() -> None:
    async def body() -> list[float]:
        started: list[float] = []
        loop = asyncio.get_running_loop()

        async def work() -> None:
            started.append(loop.time())

        await asyncio.sleep(7)
        await run_open_loop([0.5, 1.0], work, max_in_flight=1)
        return started

    started, _ = run_virtual(body())
    assert started == [7.5, 8.0]


def test_works_with_the_lazy_schedule() -> None:
    due = arrival_times([RateStage(2, 50)], start_rate=50)
    r = run(list(due), sleeper(0.005))
    assert r.completed == 100 and r.start_lag_us.max == 0


def test_empty_schedule() -> None:
    r = run([], sleeper(1))
    assert (r.completed, r.failed, r.dropped, r.latency_us.count) == (0, 0, 0, 0)


@pytest.mark.parametrize("bad", [0, -1])
def test_max_in_flight_must_be_positive(bad: int) -> None:
    with pytest.raises(ValueError, match="max_in_flight"):
        run([0.1], sleeper(0), max_in_flight=bad)


def test_elapsed_us_rounds_and_clamps_early_timer_wakeups() -> None:
    assert _elapsed_us(1.0, 1.0015) == 1500
    assert _elapsed_us(1.0, 1.0000004) == 0
    assert _elapsed_us(1.0, 1.0000006) == 1
    assert _elapsed_us(1.0, 0.985) == 0  # a timer fired one Windows tick early


def test_real_event_loop_smoke() -> None:
    # Wiring check on the real clock: 200 arrivals at 1000/s. Bounds are loose on purpose (CI
    # machines are noisy); the scheduling-accuracy budget itself belongs in a benchmark.
    r = asyncio.run(run_open_loop(every(0.001, 200), sleeper(0), max_in_flight=100))
    assert r.completed == 200
    assert r.start_lag_us.percentile(50) < 20 * MS
