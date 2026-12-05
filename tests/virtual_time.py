"""An asyncio event loop whose clock is virtual, for exact and instant timing tests.

Whenever the loop would block waiting for the next timer, it jumps the clock forward instead.
`asyncio.sleep(5)` therefore takes 5 *virtual* seconds and no real time, and every timestamp in
a test is exact. `stall(seconds)` simulates the generator's own loop being blocked by CPU work.

It relies on one long-stable CPython detail: SelectorEventLoop calls `selector.select(timeout)`
with the time until the next scheduled callback.
"""

from __future__ import annotations

import asyncio
import selectors
from collections.abc import Coroutine
from typing import Any


class _Selector(selectors.DefaultSelector):  # type: ignore[misc, valid-type]
    def __init__(self, loop: VirtualTimeLoop) -> None:
        super().__init__()
        self._loop = loop

    def select(self, timeout: float | None = None) -> list[Any]:
        ready = super().select(0)  # real I/O (the loop's self-pipe) is still serviced
        if ready or timeout == 0:
            return ready
        if timeout is None:
            raise RuntimeError("deadlock: nothing scheduled and nothing to wait for")
        self._loop.now += timeout
        return []


class VirtualTimeLoop(asyncio.SelectorEventLoop):
    def __init__(self) -> None:
        self.now = 0.0
        super().__init__(selector=_Selector(self))

    def time(self) -> float:
        return self.now

    def stall(self, seconds: float) -> None:
        """Block the loop, like synchronous CPU work would: time passes, nothing else runs."""
        self.now += seconds


def run_virtual[T](coro: Coroutine[Any, Any, T]) -> tuple[T, VirtualTimeLoop]:
    loop = VirtualTimeLoop()
    try:
        return loop.run_until_complete(coro), loop
    finally:
        loop.close()
