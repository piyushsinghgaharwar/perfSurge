from __future__ import annotations

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from perfsurge.metrics import LatencyHistogram

values = st.integers(min_value=0, max_value=10**10)
samples = st.lists(values, min_size=1, max_size=300)


def exact_percentile(data: list[int], p: float) -> int:
    ordered = sorted(data)
    return ordered[max(1, math.ceil(len(ordered) * p / 100)) - 1]


def build(data: list[int]) -> LatencyHistogram:
    h = LatencyHistogram()
    h.record_all(data)
    return h


def test_empty_histogram_refuses_to_answer() -> None:
    h = LatencyHistogram()
    assert h.count == 0
    for read in (lambda: h.min, lambda: h.max, lambda: h.mean, lambda: h.percentile(50)):
        with pytest.raises(ValueError, match="empty"):
            read()


def test_basic_stats() -> None:
    h = build([10, 20, 30, 40])
    assert (h.count, h.min, h.max, h.mean) == (4, 10, 40, 25.0)
    assert h.percentile(50) == 20
    assert h.percentile(100) == 40


def test_small_values_are_exact() -> None:
    h = build(list(range(2048)))
    for v in (0, 1, 1000, 2047):
        assert build([v]).percentile(100) == v
    assert h.percentile(50) == 1023


def test_p100_is_exactly_the_max_and_never_exceeds_it() -> None:
    assert build([123_456_789]).percentile(100) == 123_456_789
    assert build([5, 123_456_789]).percentile(100) == 123_456_789


def test_weighted_record() -> None:
    h = LatencyHistogram()
    h.record(5, count=99)
    h.record(1000)
    assert h.count == 100 and h.percentile(99) == 5 and h.percentile(100) == 1000
    assert h.mean == pytest.approx((5 * 99 + 1000) / 100)


def test_nearest_rank_at_exact_boundaries() -> None:
    # 1000 samples: p99.9 must be rank 999, not 1000 (float arithmetic gets this wrong).
    h = build([*([1] * 999), 50])
    assert h.percentile(99.9) == 1
    assert h.percentile(100) == 50
    # p50 of 4 samples is rank 2.
    assert build([1, 2, 3, 4]).percentile(50) == 2
    assert build([1, 2, 3, 4]).percentile(50.0001) == 3


def test_rank_uses_exact_decimal_arithmetic() -> None:
    # 64.4% of 250 is exactly rank 161; float math gives 161.00000000000003 -> rank 162.
    assert build(list(range(1, 251))).percentile(64.4) == 161


@pytest.mark.parametrize("bad", [0, -1, 100.0001, 101, math.nan])
def test_percentile_range(bad: float) -> None:
    with pytest.raises(ValueError, match="percentile"):
        build([1]).percentile(bad)


def test_rejects_bad_records() -> None:
    h = LatencyHistogram()
    with pytest.raises(ValueError, match=">= 0"):
        h.record(-1)
    with pytest.raises(ValueError, match="count"):
        h.record(1, count=0)
    assert h.count == 0


@given(samples, st.sampled_from([1, 25, 50, 90, 95, 99, 99.9, 100]))
def test_percentile_error_within_0_1_percent_and_never_low(data: list[int], p: float) -> None:
    got, exact = build(data).percentile(p), exact_percentile(data, p)
    assert got >= exact
    assert got - exact <= exact / 1024


@given(samples)
def test_min_max_mean_are_exact(data: list[int]) -> None:
    h = build(data)
    assert (h.min, h.max, h.count) == (min(data), max(data), len(data))
    assert h.mean == pytest.approx(sum(data) / len(data))


@given(samples, samples)
def test_merge_equals_recording_everything_in_one(a: list[int], b: list[int]) -> None:
    merged = build(a).merge(build(b))
    together = build(a + b)
    assert merged._counts == together._counts
    assert (merged.count, merged.min, merged.max) == (together.count, together.min, together.max)
    for p in (50, 95, 99, 100):
        assert merged.percentile(p) == together.percentile(p)


@given(samples, samples)
def test_merge_is_commutative(a: list[int], b: list[int]) -> None:
    ab = build(a).merge(build(b))
    ba = build(b).merge(build(a))
    assert ab._counts == ba._counts and (ab.min, ab.max) == (ba.min, ba.max)


def test_merge_with_empty_either_side() -> None:
    h = build([7, 9])
    h.merge(LatencyHistogram())
    assert (h.count, h.min, h.max) == (2, 7, 9)
    empty = LatencyHistogram().merge(h)
    assert (empty.count, empty.min, empty.max) == (2, 7, 9)


def test_merge_does_not_modify_the_source() -> None:
    src = build([5, 6])
    LatencyHistogram().merge(src)
    assert src.count == 2


def test_percentile_of_merged_beats_average_of_percentiles() -> None:
    # The reason ADR-0003 exists: worker A is fast, worker B is slow; p99 must come from the union.
    fast, slow = build([10] * 990), build([5000] * 10)
    assert fast.merge(slow).percentile(99) == 10
    assert build([10] * 989 + [5000] * 11).percentile(99) >= 4995
