# ADR-0007: In-house HDR-style histogram; arrival schedule as a pure function

**Status:** Accepted · 2026-12-03

## Context
ADR-0003 commits us to mergeable HDR histograms and to an open workload model measured from scheduled start times. Two implementation questions came up: use the `hdrhistogram` package or write our own, and where the "when is the next iteration due" logic should live.

## Decision
- **Histogram: implement the HdrHistogram bucket layout ourselves** (`perfsurge.metrics.LatencyHistogram`): 2048 exact sub-buckets, then 1024 linear sub-buckets per power of two, so error is at most 1/1024 (0.098%, inside the 0.1% budget). Counts are sparse (a dict), merging is addition, and percentiles use exact nearest-rank arithmetic (`Fraction`, not floats). Reasons: no native dependency to install on every agent platform, the hot path stays in our hands, and it is small enough (about 100 lines) to verify against an exact reference with property tests. Measured cost is about 360 ns per sample on a laptop (budget: under 1 µs). We can swap in the C package later behind the same interface if the budget regresses.
- **Schedule: a pure, lazy generator** (`perfsurge.engine.arrival_times`) that turns rate stages into due times. The k-th arrival is due when the cumulative expected arrivals (the integral of the piecewise-linear rate) reaches k. It does no I/O and takes no clock, so it is tested exhaustively. The dispatcher that sleeps until each due time and measures latency from it is a separate, later piece.

## Alternatives considered
- *`hdrhistogram` from PyPI:* faster per call in C, but adds a binary dependency and hides the bucket math we need to test.
- *Randomised (Poisson) arrivals:* realistic for many populations, but non-deterministic. Evenly spaced is the default; Poisson can be an option later.

## Consequences
We own the correctness of the histogram, which is why it is covered by property tests (error bound, merge equals recording together) and by the mutation check. Values are integers in a caller-chosen unit; the engine will use microseconds. The schedule assumes a rate that changes linearly within a stage, matching the `ramping-arrival-rate` executor.
