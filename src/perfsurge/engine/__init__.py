"""Load-generation engine."""

from perfsurge.engine.open_loop import OpenLoopResult, run_open_loop
from perfsurge.engine.schedule import RateStage, arrival_times

__all__ = ["OpenLoopResult", "RateStage", "arrival_times", "run_open_loop"]
