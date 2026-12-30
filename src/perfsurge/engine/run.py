"""Run a scenario end to end in this process: executor + HTTP journey + threshold evaluation."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from perfsurge.engine.closed_loop import run_per_vu_iterations
from perfsurge.engine.http import Journey, make_session
from perfsurge.engine.open_loop import IterationResult, run_open_loop
from perfsurge.engine.schedule import RateStage, arrival_times
from perfsurge.metrics.evaluate import Outcome, evaluate
from perfsurge.metrics.requests import RequestMetrics
from perfsurge.scenario import Scenario
from perfsurge.scenario.duration import parse_duration_ms

SUPPORTED_EXECUTORS = ("per-vu-iterations", "constant-arrival-rate", "ramping-arrival-rate")


class UnsupportedExecutor(Exception):
    pass


@dataclass
class RunReport:
    scenario: Scenario
    iterations: IterationResult
    requests: RequestMetrics
    outcomes: list[Outcome]
    elapsed_s: float

    @property
    def open_model(self) -> bool:
        return self.scenario.workload.resolved_executor != "per-vu-iterations"

    @property
    def valid_measurement(self) -> bool:
        """Dropped iterations have no latency, so thresholds cannot be trusted (ADR-0008)."""
        return self.iterations.dropped == 0

    @property
    def passed(self) -> bool:
        if not self.outcomes:
            return True
        return self.valid_measurement and all(o.passed for o in self.outcomes)


async def run_scenario(scenario: Scenario, *, max_in_flight: int = 1000) -> RunReport:
    workload = scenario.workload
    executor = workload.resolved_executor
    if executor not in SUPPORTED_EXECUTORS:
        supported = ", ".join(SUPPORTED_EXECUTORS)
        raise UnsupportedExecutor(f"executor {executor!r} is not supported yet; use {supported}")
    metrics = RequestMetrics()
    loop = asyncio.get_running_loop()
    began = loop.time()
    if executor == "per-vu-iterations":
        assert workload.vus is not None and workload.iterations is not None  # validated
        async with make_session(workload.vus) as session:
            journey = Journey(scenario, session, metrics)
            result = await run_per_vu_iterations(workload.vus, workload.iterations, journey)
    else:
        if executor == "constant-arrival-rate":
            assert workload.rate is not None and workload.duration is not None  # validated
            stages = [RateStage(parse_duration_ms(workload.duration) / 1000, workload.rate)]
            start_rate = workload.rate
        else:
            stages = [RateStage(s.duration_ms / 1000, s.target) for s in workload.stages]
            start_rate = 0.0
        async with make_session(max_in_flight) as session:
            journey = Journey(scenario, session, metrics)
            result = await run_open_loop(
                arrival_times(stages, start_rate), journey, max_in_flight=max_in_flight
            )
    elapsed = loop.time() - began
    outcomes = evaluate(scenario.parsed_thresholds(), metrics, result.latency_us)
    return RunReport(scenario, result, metrics, outcomes, elapsed)
