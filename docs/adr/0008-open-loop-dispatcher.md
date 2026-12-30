# ADR-0008: Open-loop dispatcher semantics and virtual-time testing

**Status:** Accepted · 2026-12-05

## Context
ADR-0003 says latency is measured from the scheduled start time. Turning a schedule into running work raises three questions: what happens when too much work is in flight, how failures count, and how to test timing behaviour without slow, flaky tests.

## Decision
- **`run_open_loop` starts each iteration at its due time** without waiting for earlier ones, and measures latency from the *scheduled* time to completion. A stalled generator or server therefore shows up as the latency it really caused.
- **It also records start lag** (scheduled → actual start) as the generator's health signal, which backs the README's scheduling-accuracy budget.
- **At `max_in_flight` the iteration is dropped and counted, not queued.** Queuing would turn overload into hidden waiting time. A run with drops has no latency for the dropped iterations, so it is not a valid SLO measurement, and reports must say so.
- **Failures are counted separately and kept out of the latency histogram.** Error rate has its own threshold (`http_req_failed`).
- **Timing tests run on a virtual-time event loop** (`tests/virtual_time.py`). When the loop would block for the next timer, it jumps the clock instead, so timestamps are exact and tests run instantly. It can also simulate the generator's own loop being blocked (`stall`). The helper has its own tests. One real-clock smoke test checks the production wiring.

## Alternatives considered
- *Queue when the cap is reached (as many closed-model tools effectively do):* rejected, because it hides overload.
- *Real-time tests with short intervals:* slow and flaky on shared CI runners.
- *`looptime` or similar plugins:* would work, but the helper is about 40 lines and adds no dependency.

## Consequences
The virtual loop relies on a long-stable CPython detail: `SelectorEventLoop` passes the time until the next timer to `selector.select`. If that changes, the helper's own tests fail first. The scheduling-accuracy budget is not enforced yet; it needs a real-clock benchmark.
