"""Command-line entry point.

Commands: `validate`. `run`, `agent`, `controller` and `report` arrive in later milestones
(see README roadmap).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from perfsurge import __version__
from perfsurge.scenario import ScenarioError, load_scenario_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="perfsurge",
        description="Performance testing with performance, reliability and quality first.",
    )
    parser.add_argument("--version", action="version", version=f"perfsurge {__version__}")
    sub = parser.add_subparsers(dest="command")
    validate = sub.add_parser("validate", help="check a scenario file without running it")
    validate.add_argument("scenario", type=Path, help="path to a scenario YAML file")
    return parser


def _validate(path: Path) -> int:
    try:
        scenario = load_scenario_file(path)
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
    print(
        f"OK: {scenario.name} ({len(scenario.steps)} steps, {scenario.workload.resolved_executor})"
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "validate":
        return _validate(args.scenario)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
