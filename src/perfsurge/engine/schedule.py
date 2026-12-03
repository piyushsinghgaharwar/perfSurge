"""Open-model arrival schedule (ADR-0003).

In an open model, iterations start on a clock that does not care whether the system under test
is keeping up. This module only answers *when* each iteration is due; latency is later measured
from that scheduled time, so a stalled server shows up as the large latencies it really causes.

A schedule is a list of stages. Within a stage the arrival rate moves linearly from the previous
stage's target (or `start_rate` for the first stage) to this stage's target. The k-th arrival is
due when the cumulative expected number of arrivals reaches k.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from math import sqrt


@dataclass(frozen=True)
class RateStage:
    duration_s: float
    target_rate: float  # arrivals per second at the end of the stage

    def __post_init__(self) -> None:
        if self.duration_s <= 0:
            raise ValueError(f"stage duration must be > 0, got {self.duration_s}")
        if self.target_rate < 0:
            raise ValueError(f"stage target rate must be >= 0, got {self.target_rate}")


def arrival_times(stages: Sequence[RateStage], start_rate: float = 0.0) -> Iterator[float]:
    """Yield each arrival's due time in seconds from test start, in non-decreasing order.

    Lazy, so a multi-hour soak test never materialises its schedule.
    """
    if start_rate < 0:
        raise ValueError(f"start_rate must be >= 0, got {start_rate}")
    emitted = 0  # arrivals produced so far
    base = 0.0  # expected arrivals at the start of the current stage
    stage_start = 0.0
    rate0 = start_rate
    for stage in stages:
        d, rate1 = stage.duration_s, stage.target_rate
        slope_half = (rate1 - rate0) / (2 * d)  # N(t) = rate0*t + slope_half*t^2 within the stage
        stage_total = base + (rate0 + rate1) / 2 * d
        # The tiny tolerance keeps an arrival due exactly at a stage boundary from being lost
        # to floating-point error (e.g. 10/s for 1s must yield 10 arrivals, not 9).
        while emitted + 1 <= stage_total + 1e-9:  # need > 0 here, so denom > 0 below
            need = max(emitted + 1 - base, 0.0)
            denom = rate0 + sqrt(max(rate0 * rate0 + 4 * slope_half * need, 0.0))
            t = 2 * need / denom
            yield stage_start + min(t, d)
            emitted += 1
        base = stage_total
        stage_start += d
        rate0 = rate1
