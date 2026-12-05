"""A mergeable latency histogram with 3 significant digits (ADR-0003).

Same bucket layout as HdrHistogram: values below 2048 are exact, above that each power-of-two
range is split into 1024 linear sub-buckets, so a value is off by at most 1/1024 (0.098%).
Counts are sparse (a dict), so memory scales with the distinct buckets hit, not with the range.

Values are non-negative integers; callers pick the unit (perfSurge records microseconds).
Histograms merge losslessly, which is what makes cluster-wide percentiles exact.
"""

from __future__ import annotations

from collections.abc import Iterable
from fractions import Fraction
from math import ceil
from typing import Self

_SUB_BITS = 11  # 2048 sub-buckets in bucket 0 -> 3 significant digits
_MASK = (1 << _SUB_BITS) - 1
_KEY_SPAN = 1 << _SUB_BITS  # key = bucket * _KEY_SPAN + sub_bucket


def _key(value: int) -> int:
    bucket = (value | _MASK).bit_length() - _SUB_BITS
    return bucket * _KEY_SPAN + (value >> bucket)


def _highest_equivalent(key: int) -> int:
    bucket, sub = divmod(key, _KEY_SPAN)
    return ((sub + 1) << bucket) - 1


class LatencyHistogram:
    __slots__ = ("_counts", "_max", "_min", "_sum", "_total")

    def __init__(self) -> None:
        self._counts: dict[int, int] = {}
        self._total = 0
        self._sum = 0
        self._min = 0
        self._max = 0

    def record(self, value: int, count: int = 1) -> None:
        if value < 0:
            raise ValueError(f"latency must be >= 0, got {value}")
        if count < 1:
            raise ValueError(f"count must be >= 1, got {count}")
        key = _key(value)
        self._counts[key] = self._counts.get(key, 0) + count
        if self._total == 0:
            self._min = self._max = value
        elif value < self._min:
            self._min = value
        elif value > self._max:
            self._max = value
        self._total += count
        self._sum += value * count

    def record_all(self, values: Iterable[int]) -> None:
        for value in values:
            self.record(value)

    def merge(self, other: LatencyHistogram) -> Self:
        """Add `other` into this histogram. Equivalent to having recorded both streams here."""
        if other._total == 0:
            return self
        if self._total == 0:
            self._min, self._max = other._min, other._max
        else:
            self._min = min(self._min, other._min)
            self._max = max(self._max, other._max)
        for key, n in other._counts.items():
            self._counts[key] = self._counts.get(key, 0) + n
        self._total += other._total
        self._sum += other._sum
        return self

    @property
    def count(self) -> int:
        return self._total

    @property
    def min(self) -> int:
        self._require_data()
        return self._min

    @property
    def max(self) -> int:
        self._require_data()
        return self._max

    @property
    def mean(self) -> float:
        self._require_data()
        return self._sum / self._total

    def percentile(self, p: float) -> int:
        """Smallest recorded-bucket value covering at least p% of samples (0 < p <= 100).

        Never below the true value and at most 0.098% above it; p=100 is exactly the maximum.
        """
        if not 0 < p <= 100:
            raise ValueError(f"percentile must be in (0, 100], got {p}")
        self._require_data()
        # Nearest-rank, computed exactly: float math would turn 99.9% of 1000 into rank 1000.
        target = ceil(Fraction(str(p)) * self._total / 100)
        seen = 0
        for key in sorted(self._counts):
            seen += self._counts[key]
            if seen >= target:
                return min(_highest_equivalent(key), self._max)
        raise AssertionError("unreachable: counts sum to total")

    def _require_data(self) -> None:
        if self._total == 0:
            raise ValueError("histogram is empty")
