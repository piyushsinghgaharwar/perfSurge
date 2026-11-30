---
id: deriving-slos
title: Deriving SLOs from requirements
level: foundation
related_features: [slo-wizard, capacity-calculator, thresholds, grafana-integration]
---

# Deriving SLOs from requirements

Requirements describe what the business needs. **SLOs** turn that into something engineering can
measure continuously, both in a load test and in production.

## Vocabulary

| Term | Meaning | Example |
|---|---|---|
| **SLI** (indicator) | A measurement, usually *good events / valid events* | Proportion of checkout requests served in < 800 ms |
| **SLO** (objective) | A target for an SLI over a window | 99% over 28 days |
| **Error budget** | `1 − SLO`, the amount of failure you can afford | 1% of checkout requests may be slower than 800 ms |
| **SLA** (agreement) | A contractual promise, looser than the SLO | 98%, with service credits if breached |

## A five-step method

**1. Pick the journeys that matter.** Start with 3–5 critical user journeys (login, search, checkout),
not every endpoint.

**2. Choose SLIs the user would notice.** Usually *availability* (non-5xx responses) and *latency*
(fraction under a threshold). Measure as close to the user as you can.

**3. Set the threshold from user expectations, and the target from reality.**
- *Threshold* ("fast enough"): from requirements, e.g. 800 ms for checkout.
- *Target* ("how often"): start from current production performance, not an aspirational figure.
  If you already meet 800 ms for 99.4% of requests, set 99% and tighten later.

**4. Size the load the SLO must hold under.** Little's Law links throughput, latency and
concurrency:

```
concurrency = arrival rate × time in system
```

3,000 checkouts/min = 50/s. At ~0.6 s each, that's **~30 requests in flight** at the service. Peaks
matter more than averages: if daily volume is 1.2 M checkouts with a peak factor of 4,
`peak RPS = 1.2M / 86,400 × 4 ≈ 56/s`.

**5. Translate into test thresholds and production alerts.**

```yaml
thresholds:
  http_req_duration{journey:checkout}: ["p(99) < 800ms"]
  http_req_failed{journey:checkout}:   ["rate < 0.001"]
```

In production, alert on **error budget burn rate** (for example, 2% of the monthly budget consumed in one hour)
rather than raw thresholds. That way you get paged for real user impact, not noise.

## Common mistakes

- **SLOs on averages.** A mean of 200 ms can hide a p99 of 6 s.
- **Too many SLOs.** If everything is critical, nothing is.
- **100% targets.** These leave no budget for deploys, experiments or dependencies.
- **Load tests that ignore the SLO.** If the test thresholds and production SLOs differ, one of them is wrong.

## In perfSurge

- The **SLO wizard** walks through these five steps and outputs both test thresholds and Prometheus
  alert rules.
- The **capacity calculator** shows the Little's Law arithmetic, so the target load is explainable.
- Run reports show **SLO compliance and error budget consumed**, not just raw percentiles.

**Previous:** [← Why requirements come first](01-why-requirements.md)
