"""Open-model dispatcher: start work on schedule, measure latency from the schedule (ADR-0003).

Each iteration starts at its due time whether or not earlier ones have finished. Latency runs
from the *scheduled* time to completion, so if the system under test (or the generator itself)
stalls, the delay shows up in the results instead of being silently skipped: this is what avoids
coordinated omission.

Two histograms come back, both in microseconds:
* `latency_us`: scheduled start -> completion, for iterations that succeeded.
* `start_lag_us`: scheduled start -> actual start. This is the generator's own health signal
  (ADR-0002: a blocked event loop skews latency); README budget: 99% within 1 ms.

`max_in_flight` bounds concurrency. When it is reached the iteration is *dropped* and counted,
not queued: queuing would hide the overload. Dropped iterations have no latency, so a run with
drops is not a valid SLO measurement and reports must say so.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field

from perfsurge.metrics import LatencyHistogram


@dataclass
class OpenLoopResult:
    latency_us: LatencyHistogram = field(default_factory=LatencyHistogram)
    start_lag_us: LatencyHistogram = field(default_factory=LatencyHistogram)
    completed: int = 0
    failed: int = 0
    dropped: int = 0


def _elapsed_us(start: float, end: float) -> int:
    # Event-loop timers may fire up to one clock tick early (about 15 ms on Windows), so a
    # tiny negative elapsed time is real and means "on time".
    return max(0, round((end - start) * 1_000_000))


async def run_open_loop(
    due_times: Iterable[float],
    work: Callable[[], Awaitable[object]],
    *,
    max_in_flight: int,
) -> OpenLoopResult:
    """Run `work` once per due time (seconds from now, non-decreasing); wait for all to finish.

    Exceptions from `work` count as failures; cancellation propagates and cancels in-flight work.
    """
    if max_in_flight < 1:
        raise ValueError(f"max_in_flight must be >= 1, got {max_in_flight}")
    loop = asyncio.get_running_loop()
    result = OpenLoopResult()
    in_flight = 0

    async def iteration(scheduled: float) -> None:
        nonlocal in_flight
        result.start_lag_us.record(_elapsed_us(scheduled, loop.time()))
        try:
            await work()
        except Exception:
            result.failed += 1
        else:
            result.completed += 1
            result.latency_us.record(_elapsed_us(scheduled, loop.time()))
        finally:
            in_flight -= 1

    start = loop.time()
    async with asyncio.TaskGroup() as tasks:  # owns the tasks; cancels them if we are cancelled
        for due in due_times:
            scheduled = start + due
            delay = scheduled - loop.time()
            if delay > 0:
                await asyncio.sleep(delay)
            if in_flight >= max_in_flight:
                result.dropped += 1
                continue
            in_flight += 1
            tasks.create_task(iteration(scheduled))
    return result
