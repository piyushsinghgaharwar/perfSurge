"""Evaluate scenario thresholds against a finished run.

A threshold with no matching data **fails**: a typo in a tag value (`endpoint:chekout`) must
not turn a pass/fail gate into a silent pass (same reasoning as ADR-0006).
"""

from __future__ import annotations

from dataclasses import dataclass

from perfsurge.metrics.histogram import LatencyHistogram
from perfsurge.metrics.requests import RequestMetrics
from perfsurge.scenario.threshold import Threshold


@dataclass(frozen=True)
class Outcome:
    threshold: Threshold
    observed: float | None  # None: no matching data
    passed: bool


def _duration_ms(hist: LatencyHistogram, t: Threshold) -> float:
    if t.aggregation == "percentile":
        assert t.percentile is not None
        return hist.percentile(t.percentile) / 1000
    return {"avg": hist.mean, "min": hist.min, "max": hist.max}[t.aggregation] / 1000


def _observe(
    t: Threshold, requests: RequestMetrics, iterations_us: LatencyHistogram
) -> float | None:
    if t.metric == "iteration_duration":
        return _duration_ms(iterations_us, t) if iterations_us.count else None
    series = list(requests.matching(t.tags))
    if t.metric == "http_req_duration":
        merged = LatencyHistogram()
        for s in series:
            merged.merge(s.durations_us)
        return _duration_ms(merged, t) if merged.count else None
    total = sum(s.total for s in series)
    if total == 0:
        return None
    if t.metric == "http_req_failed":
        return sum(s.failed for s in series) / total
    return float(total)  # http_reqs


def evaluate(
    thresholds: list[Threshold], requests: RequestMetrics, iterations_us: LatencyHistogram
) -> list[Outcome]:
    outcomes = []
    for t in thresholds:
        observed = _observe(t, requests, iterations_us)
        outcomes.append(Outcome(t, observed, observed is not None and t.passes(observed)))
    return outcomes
