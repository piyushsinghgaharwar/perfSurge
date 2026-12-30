"""Plain-text run summary for the terminal and CI logs."""

from __future__ import annotations

from perfsurge.engine.run import RunReport
from perfsurge.metrics.evaluate import Outcome
from perfsurge.metrics.histogram import LatencyHistogram
from perfsurge.scenario.threshold import METRICS

START_LAG_BUDGET_US = 1_000  # README: 99% of iterations start within 1 ms of schedule


def _ms(us: float) -> str:
    return f"{us / 1000:.1f}ms"


def _spread(h: LatencyHistogram) -> str:
    if not h.count:
        return "no samples"
    return (
        "  ".join(
            f"{label} {_ms(h.percentile(p))}"
            for label, p in (("p50", 50), ("p95", 95), ("p99", 99))
        )
        + f"  max {_ms(h.max)}"
    )


def _observed(o: Outcome) -> str:
    if o.observed is None:
        return "no data"
    unit = METRICS[o.threshold.metric]
    if unit == "ms":
        return f"{o.observed:.1f}ms"
    return f"{o.observed:.4f}" if unit == "rate" else f"{o.observed:.0f}"


def format_summary(report: RunReport) -> str:
    it = report.iterations
    s = report.scenario
    lines = [
        f"{s.name} · {s.workload.resolved_executor} · {report.elapsed_s:.2f}s",
        "",
        f"iterations  completed {it.completed}  failed {it.failed}  dropped {it.dropped}",
        f"  latency ({'from schedule' if report.open_model else 'from actual start'})  "
        + _spread(it.latency_us),
    ]
    if it.start_lag_us.count:
        lines.append(f"  start lag  p99 {_ms(it.start_lag_us.percentile(99))}")

    lines += [
        "",
        "requests",
        f"  {'endpoint':<24} {'method':<7} {'count':>6} {'failed':>6}  latency",
    ]
    for tags, series in sorted(report.requests.series.items()):
        t = dict(tags)
        lines.append(
            f"  {t['endpoint']:<24} {t['method']:<7} {series.total:>6} {series.failed:>6}  "
            + _spread(series.durations_us)
        )

    if report.requests.failure_reasons:
        lines += ["", "failures"]
        for reason, count in report.requests.failure_reasons.most_common():
            lines.append(f"  {count:>6}  {reason}")

    if report.outcomes:
        lines += ["", "thresholds"]
        for o in report.outcomes:
            key = o.threshold.metric + (
                "{" + ",".join(f"{k}:{v}" for k, v in o.threshold.tags) + "}"
                if o.threshold.tags
                else ""
            )
            lines.append(
                f"  {'pass' if o.passed else 'FAIL'}  {key}  {o.threshold.source}"
                f"  (observed {_observed(o)})"
            )

    warnings = []
    if it.dropped:
        warnings.append(
            f"{it.dropped} iterations dropped at --max-in-flight: their latency is unknown, "
            "so this run is not a valid SLO measurement"
        )
    if it.start_lag_us.count and it.start_lag_us.percentile(99) > START_LAG_BUDGET_US:
        warnings.append(
            "start lag p99 is above 1 ms: the load generator may be saturated, which skews latency"
        )
    if not report.open_model and report.outcomes:
        warnings.append(
            "closed-model executor: latency excludes queueing delay; use an arrival-rate "
            "executor for SLO testing"
        )
    if warnings:
        lines += ["", "warnings"] + [f"  - {w}" for w in warnings]

    if report.outcomes:
        failed = sum(not o.passed for o in report.outcomes)
        verdict = (
            "PASSED"
            if report.passed
            else (
                f"FAILED ({failed} of {len(report.outcomes)} thresholds)"
                if failed
                else "FAILED (invalid measurement)"
            )
        )
        lines += ["", f"result: {verdict}"]
    return "\n".join(lines)
