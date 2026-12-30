"""Closed-model executor `per-vu-iterations`: N users, each running M iterations back to back.

Closed model: a user starts its next iteration only after the previous one finishes, so a slow
system automatically receives less load and latency is measured from the *actual* start.
That makes it right for smoke tests and wrong for SLO measurement (ADR-0003).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from perfsurge.engine.open_loop import IterationResult, elapsed_us


async def run_per_vu_iterations(
    vus: int, iterations: int, work: Callable[[], Awaitable[object]]
) -> IterationResult:
    if vus < 1 or iterations < 1:
        raise ValueError(f"vus and iterations must be >= 1, got {vus} and {iterations}")
    loop = asyncio.get_running_loop()
    result = IterationResult()

    async def user() -> None:
        for _ in range(iterations):
            began = loop.time()
            try:
                await work()
            except Exception:
                result.failed += 1
            else:
                result.completed += 1
                result.latency_us.record(elapsed_us(began, loop.time()))

    async with asyncio.TaskGroup() as users:
        for _ in range(vus):
            users.create_task(user())
    return result
