# ADR-0003: HDR histograms and an open workload model

**Status:** Accepted · 2026-11-30

## Context
Two common measurement errors make load-test results look better than reality:
1. **Averages and sampled percentiles** hide tail latency, and percentiles can't be averaged across workers.
2. **Coordinated omission.** In closed-loop tools, a stalled server also stalls the generator, so the slow period is under-sampled.

## Decision
- Record latency into **HDR histograms** (3 significant digits) per worker, per second, per tag set. Histograms merge losslessly, so cluster-wide percentiles are exact.
- Provide **arrival-rate executors** (open model) and measure latency from the **scheduled** start time.
- Closed-model executors remain available, but the UI flags their limits for SLO testing.

## Consequences
Percentiles are accurate and mergeable. Memory per histogram is bounded (~tens of KB). The "intended vs actual" start time becomes part of the core scheduler contract.
