"""Command-line entry point.

Commands: `validate`, `run`. `agent`, `controller` and `report` arrive in later milestones
(see README roadmap).

Exit codes: 0 success; 1 invalid scenario; 2 cannot run (unreadable file, unsupported
executor, interrupted); 3 thresholds failed or the measurement is invalid.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path

from perfsurge import __version__
from perfsurge.engine.run import UnsupportedExecutor, run_scenario
from perfsurge.report import format_summary
from perfsurge.scenario import Scenario, ScenarioError, load_scenario_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="perfsurge",
        description="Performance testing with performance, reliability and quality first.",
    )
    parser.add_argument("--version", action="version", version=f"perfsurge {__version__}")
    sub = parser.add_subparsers(dest="command")
    validate = sub.add_parser("validate", help="check a scenario file without running it")
    validate.add_argument("scenario", type=Path, help="path to a scenario YAML file")
    run = sub.add_parser("run", help="run a scenario in this process and check its thresholds")
    run.add_argument("scenario", type=Path, help="path to a scenario YAML file")
    run.add_argument(
        "--max-in-flight",
        type=int,
        default=1000,
        help="arrival-rate executors: concurrent iterations before new ones are dropped",
    )
    return parser


def _load(path: Path) -> Scenario | int:
    """The scenario, or the exit code to return after printing why it could not be loaded."""
    try:
        return load_scenario_file(path)
    except (OSError, UnicodeDecodeError) as exc:
        reason = (
            exc.strerror if isinstance(exc, OSError) and exc.strerror else "not valid UTF-8 text"
        )
        print(f"perfsurge: cannot read {path}: {reason}", file=sys.stderr)
        return 2
    except ScenarioError as exc:
        for problem in exc.problems:
            where = f"{path}:{problem.line}" if problem.line else str(path)
            label = f" {problem.path}:" if problem.path else ""
            print(f"{where}:{label} {problem.message}", file=sys.stderr)
        return 1


def _validate(path: Path) -> int:
    scenario = _load(path)
    if isinstance(scenario, int):
        return scenario
    print(
        f"OK: {scenario.name} ({len(scenario.steps)} steps, {scenario.workload.resolved_executor})"
    )
    return 0


def _run(path: Path, max_in_flight: int) -> int:
    if max_in_flight < 1:
        print("perfsurge: --max-in-flight must be >= 1", file=sys.stderr)
        return 2
    scenario = _load(path)
    if isinstance(scenario, int):
        return scenario
    try:
        report = asyncio.run(run_scenario(scenario, max_in_flight=max_in_flight))
    except UnsupportedExecutor as exc:
        print(f"perfsurge: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("perfsurge: interrupted", file=sys.stderr)
        return 2
    print(format_summary(report))
    return 0 if report.passed else 3


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "validate":
        return _validate(args.scenario)
    if args.command == "run":
        return _run(args.scenario, args.max_in_flight)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
