---
id: why-requirements
title: Why performance requirements come first
level: foundation
related_features: [slo-wizard, requirements-questionnaire, thresholds]
---

# Why performance requirements come first

**A performance test without requirements can't fail, so it can't tell you anything.**

"Run a load test and see how it does" yields a pile of numbers with nothing to compare them to. Is a
p95 of 480 ms good? It depends on whether the user is loading a dashboard or authorising a card
payment, and on whether 50 or 5,000 people are doing it at once.

## What a good performance requirement contains

A useful requirement is **specific, measurable and tied to a user journey**:

> During the Black Friday peak (**3,000 checkouts/min**, **8,000 concurrent browsing sessions**),
> the **checkout** journey completes with **p95 < 800 ms** and **p99 < 2 s**, with **< 0.1%
> failed requests**, for a **sustained 2 hours**.

| Element | Example | Without it… |
|---|---|---|
| **Journey** | Checkout | You test whatever endpoint is easiest |
| **Load** | 3,000 checkouts/min | You guess a number of "users" |
| **Latency targets as percentiles** | p95 < 800 ms, p99 < 2 s | Averages hide the users having a bad time |
| **Error budget** | < 0.1% failed | "Fast" errors look like great performance |
| **Duration** | 2 hours sustained | Memory leaks and pool exhaustion never surface |
| **Conditions** | Peak event, production-like data | Results don't transfer to reality |

## Where the numbers come from

1. **Production telemetry.** Current traffic, peak-to-average ratio, journey mix.
2. **Business forecasts.** Marketing campaigns, seasonal peaks, growth targets.
3. **User expectations.** Research and competitive benchmarks for perceived responsiveness.
4. **Contracts.** External SLAs you owe customers, and the ones your dependencies owe you.

If none of these exist, write down an explicit assumption ("we assume 2× last year's peak") and get
it signed off. **An agreed assumption beats an implicit guess.**

## Why "first"?

Requirements discovered late are expensive. Architecture decisions such as synchronous vs
asynchronous, caching strategy and data model set the performance ceiling. Finding out in the final
week before launch that checkout needs 10× its current throughput is a redesign, not a tuning exercise.

## In perfSurge

- The **requirements questionnaire** turns these questions into a draft document and flags gaps.
- Requirements become **thresholds** on your scenario, so every run returns a clear pass or fail.
- perfSurge warns when you run a test that has no thresholds.

**Next:** [Deriving SLOs from requirements →](02-deriving-slos.md)
