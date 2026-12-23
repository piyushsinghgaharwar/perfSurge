"""Threshold keys and expressions, e.g. `http_req_duration{tag:x}: ["p(95) < 300ms"]`."""

from __future__ import annotations

import operator
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from perfsurge.scenario.duration import parse_duration_ms

# Metric name -> its unit. Duration metrics are compared in milliseconds.
METRICS: dict[str, Literal["ms", "rate", "count"]] = {
    "http_req_duration": "ms",
    "iteration_duration": "ms",
    "http_req_failed": "rate",
    "http_reqs": "count",
}

_KEY = re.compile(r"(?P<metric>\w+)(?:\{(?P<tags>[^{}]*)\})?")
_EXPR = re.compile(
    r"(?P<agg>p\(\s*(?P<pct>[0-9.]+)\s*\)|avg|min|max|rate|count)\s*"
    r"(?P<op><=|>=|<|>)\s*(?P<value>[0-9.]+(?:ms|s|m|h)?)"
)
_OPS: dict[str, Callable[[float, float], bool]] = {
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}
# Which aggregations make sense for each metric unit.
_AGGS_BY_UNIT: dict[str, set[str]] = {
    "ms": {"percentile", "avg", "min", "max"},
    "rate": {"rate"},
    "count": {"count"},
}


@dataclass(frozen=True)
class Threshold:
    """A pass/fail condition on one aggregation of one metric (optionally tag-filtered)."""

    metric: str
    tags: tuple[tuple[str, str], ...]
    aggregation: str  # "percentile" | "avg" | "min" | "max" | "rate" | "count"
    percentile: float | None
    op: str
    value: float  # milliseconds for duration metrics, otherwise the bare number
    source: str  # original expression, for reports

    def passes(self, observed: float) -> bool:
        return _OPS[self.op](observed, self.value)


def parse_threshold(key: str, expression: str) -> Threshold:
    """Parse one `key` + `expression` pair. Raises ValueError with a user-facing message."""
    key_match = _KEY.fullmatch(key.strip())
    if key_match is None:
        raise ValueError(
            f"invalid threshold key {key!r}: expected `metric` or `metric{{tag:value}}`"
        )
    metric = key_match["metric"]
    if metric not in METRICS:
        raise ValueError(f"unknown metric {metric!r}: expected one of {', '.join(sorted(METRICS))}")
    unit = METRICS[metric]
    if metric == "iteration_duration" and key_match["tags"]:
        raise ValueError("iteration_duration has no tags; use http_req_duration{...} per step")

    tags: list[tuple[str, str]] = []
    if key_match["tags"]:
        for pair in key_match["tags"].split(","):
            name, sep, tag_value = (part.strip() for part in pair.partition(":"))
            if not sep or not name or not tag_value:
                raise ValueError(f"invalid tag {pair.strip()!r} in {key!r}: expected name:value")
            if any(name == seen for seen, _ in tags):
                raise ValueError(f"duplicate tag {name!r} in {key!r}: it could never match")
            tags.append((name, tag_value))

    expr_match = _EXPR.fullmatch(expression.strip())
    if expr_match is None:
        raise ValueError(
            f"invalid threshold {expression!r}: expected e.g. `p(95) < 300ms` or `rate < 0.01`"
        )
    agg_text = expr_match["agg"]
    percentile: float | None = None
    if agg_text.startswith("p("):
        aggregation = "percentile"
        try:
            percentile = float(expr_match["pct"])
        except ValueError:
            raise ValueError(f"invalid percentile in {expression!r}") from None
        if not 0 < percentile <= 100:
            raise ValueError(f"percentile must be in (0, 100], got {percentile:g}")
    else:
        aggregation = agg_text
    if aggregation not in _AGGS_BY_UNIT[unit]:
        raise ValueError(f"{agg_text!r} cannot be applied to {metric}")

    raw = expr_match["value"]
    if raw[-1].isalpha():
        if unit != "ms":
            raise ValueError(f"{metric} is not a duration; drop the unit in {raw!r}")
        value = float(parse_duration_ms(raw))
    else:
        try:
            value = float(raw)
        except ValueError:
            raise ValueError(f"invalid number {raw!r}") from None
    return Threshold(
        metric=metric,
        tags=tuple(tags),
        aggregation=aggregation,
        percentile=percentile,
        op=expr_match["op"],
        value=value,
        source=expression.strip(),
    )
