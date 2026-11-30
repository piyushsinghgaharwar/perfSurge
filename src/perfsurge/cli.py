"""Command-line entry point.

M0 ships only `--version`; `run`, `agent`, `controller` and `report` arrive in later milestones
(see README roadmap).
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from perfsurge import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="perfsurge",
        description="Performance testing with performance, reliability and quality first.",
    )
    parser.add_argument("--version", action="version", version=f"perfsurge {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
