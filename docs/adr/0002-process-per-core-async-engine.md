# ADR-0002: Process-per-core asyncio engine on uvloop

**Status:** Accepted · 2026-11-30

## Context
Load generation is I/O-bound, but Python's GIL prevents threads from running Python code in parallel. Thread-per-VU designs hit a CPU ceiling early and waste memory on thread stacks.

## Decision
Each generator runs **one worker process per CPU core**. Each worker runs an **asyncio event loop on uvloop** and hosts thousands of virtual users as coroutines, using **aiohttp** for HTTP/1.1. The scheduler/VU hot path lives behind a narrow interface.

## Alternatives considered
- **Threads (JMeter-style):** blocked by the GIL in CPython.
- **gevent (Locust):** monkey-patching is fragile and less compatible with the modern async ecosystem.
- **Rust core from day one:** fastest, but slows iteration. The narrow interface leaves it open as a later option (via PyO3).

## Consequences
Near-linear scaling across cores. Per-worker metrics must be merged (see ADR-0003). Event-loop lag must be monitored, because a blocked loop skews latency.
