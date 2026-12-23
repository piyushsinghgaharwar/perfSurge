"""Per-request metrics, keyed by tags, and the summaries thresholds are evaluated against.

Every request is tagged `endpoint` (the step name) and `method`. Durations are recorded in
microseconds and only for successful requests; failures are counted (ADR-0009).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

from perfsurge.metrics.histogram import LatencyHistogram

Tags = tuple[tuple[str, str], ...]  # sorted (name, value) pairs: hashable and order-independent


def make_tags(tags: Mapping[str, str]) -> Tags:
    return tuple(sorted(tags.items()))


@dataclass
class Series:
    durations_us: LatencyHistogram = field(default_factory=LatencyHistogram)
    total: int = 0
    failed: int = 0


@dataclass
class RequestMetrics:
    series: dict[Tags, Series] = field(default_factory=dict)
    failure_reasons: Counter[str] = field(default_factory=Counter)

    def record(self, tags: Mapping[str, str], *, duration_us: int | None, failed: bool) -> None:
        series = self.series.setdefault(make_tags(tags), Series())
        series.total += 1
        if failed:
            series.failed += 1
        elif duration_us is not None:
            series.durations_us.record(duration_us)

    def matching(self, selector: Tags) -> Iterator[Series]:
        """Series whose tags include every (name, value) in `selector`."""
        wanted = set(selector)
        return (s for tags, s in self.series.items() if wanted.issubset(tags))
