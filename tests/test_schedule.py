from __future__ import annotations

import itertools
import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from perfsurge.engine.schedule import RateStage, arrival_times


def times(stages: list[RateStage], start_rate: float = 0.0) -> list[float]:
    return list(arrival_times(stages, start_rate))


def test_constant_rate_is_evenly_spaced() -> None:
    got = times([RateStage(2, 10)], start_rate=10)
    assert len(got) == 20
    assert got == pytest.approx([(k + 1) / 10 for k in range(20)])


def test_stage_boundary_arrival_is_not_lost_to_float_error() -> None:
    assert len(times([RateStage(1, 10)], start_rate=10)) == 10
    assert len(times([RateStage(3, 0.1)], start_rate=0.1)) == 0  # 0.3 expected: none due yet
    assert len(times([RateStage(10, 0.1)], start_rate=0.1)) == 1


@pytest.mark.parametrize(("rate", "seconds", "expected"), [(0.7, 90, 63), (0.7, 30, 21)])
def test_float_error_at_stage_end_neither_loses_nor_overshoots(
    rate: float, seconds: int, expected: int
) -> None:
    # 0.7/s for 90s sums to 62.99999999999999 (must still yield 63), and for 30s the last arrival
    # computes to 30.000000000000004 (must be clamped to the stage end).
    got = times([RateStage(seconds, rate)], start_rate=rate)
    assert len(got) == expected
    assert max(got) <= seconds


def test_ramp_from_zero_matches_the_integral() -> None:
    # 0 -> 10/s over 10s: expect 50 arrivals, the k-th when t^2/2 = k, i.e. t = sqrt(2k).
    got = times([RateStage(10, 10)])
    assert len(got) == 50
    assert got == pytest.approx([math.sqrt(2 * (k + 1)) for k in range(50)])


def test_ramp_down_to_zero() -> None:
    # 10 -> 0 over 10s: 50 arrivals, the last one at the very end.
    got = times([RateStage(10, 0)], start_rate=10)
    assert len(got) == 50
    assert got[-1] == pytest.approx(10.0)
    assert all(b - a >= 0 for a, b in itertools.pairwise(got))


def test_multi_stage_ramp_hold_ramp() -> None:
    stages = [RateStage(10, 10), RateStage(10, 10), RateStage(10, 0)]
    got = times(stages)
    assert len(got) == 50 + 100 + 50
    # Hold stage is evenly spaced at 10/s: the 100 arrivals in (10, 20] are 0.1s apart.
    hold = [t for t in got if 10 < t <= 20]
    assert len(hold) == 100
    assert [b - a for a, b in itertools.pairwise(hold)] == pytest.approx([0.1] * 99)


def test_zero_rate_stage_produces_nothing_then_resumes() -> None:
    got = times([RateStage(5, 0), RateStage(5, 0), RateStage(2, 10)], start_rate=0)
    assert len(got) == 10 and min(got) > 10


def test_empty_schedule() -> None:
    assert times([]) == []


def test_is_lazy() -> None:
    it = arrival_times([RateStage(10**9, 1000)], start_rate=1000)
    assert [next(it) for _ in range(3)] == pytest.approx([0.001, 0.002, 0.003])


@pytest.mark.parametrize(
    "make",
    [lambda: RateStage(0, 1), lambda: RateStage(-1, 1), lambda: RateStage(1, -1)],
)
def test_stage_validation(make: object) -> None:
    with pytest.raises(ValueError, match="stage"):
        make()  # type: ignore[operator]


def test_negative_start_rate_rejected() -> None:
    with pytest.raises(ValueError, match="start_rate"):
        list(arrival_times([RateStage(1, 1)], start_rate=-1))


stage_st = st.builds(
    RateStage,
    duration_s=st.floats(0.5, 30, allow_nan=False),
    target_rate=st.floats(0, 200, allow_nan=False),
)


@given(st.lists(stage_st, min_size=1, max_size=5), st.floats(0, 200, allow_nan=False))
def test_properties_order_bounds_and_count(stages: list[RateStage], start: float) -> None:
    got = times(stages, start)
    total = sum(s.duration_s for s in stages)
    # non-decreasing and inside the test window
    assert all(a <= b for a, b in itertools.pairwise(got))
    assert all(0 <= t <= total + 1e-9 for t in got)
    # count equals the integral of the rate (trapezoids), rounded down
    expected, rate = 0.0, start
    for s in stages:
        expected += (rate + s.target_rate) / 2 * s.duration_s
        rate = s.target_rate
    assert len(got) == math.floor(expected + 1e-9)


@given(st.lists(stage_st, min_size=1, max_size=4))
def test_cumulative_count_tracks_the_integral_at_every_stage_end(stages: list[RateStage]) -> None:
    got = times(stages)
    elapsed, rate, expected = 0.0, 0.0, 0.0
    for s in stages:
        expected += (rate + s.target_rate) / 2 * s.duration_s
        elapsed += s.duration_s
        rate = s.target_rate
        done = sum(1 for t in got if t <= elapsed + 1e-9)
        assert abs(done - expected) < 1 + 1e-6
