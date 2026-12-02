"""Poor-man's mutation testing: break the source one way at a time; the suite must notice.

Run:  python tools/mutation_check.py     (exit 1 if any mutant survives)
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
S = "src/perfsurge/scenario/"

# (file, original text, mutated text) -- each `original` must occur exactly once.
MUTANTS: list[tuple[str, str, str]] = [
    (S + "duration.py", '"h": 3_600_000', '"h": 360_000'),
    (S + "duration.py", "if ms <= 0", "if ms < 0"),
    (S + "duration.py", "_PATTERN.fullmatch(text)", "_PATTERN.match(text)"),
    (S + "threshold.py", '"<": operator.lt', '"<": operator.le'),
    (S + "threshold.py", "if not 0 < percentile <= 100", "if not 0 <= percentile <= 100"),
    (S + "threshold.py", "if not 0 < percentile <= 100", "if not 0 < percentile < 100"),
    (S + "threshold.py", 'if unit != "ms":', "if False:"),
    (S + "threshold.py", "if aggregation not in _AGGS_BY_UNIT[unit]:", "if False:"),
    (S + "threshold.py", "if metric not in METRICS:", "if False:"),
    (S + "model.py", 'extra="forbid"', 'extra="ignore"'),
    (S + "model.py", "frozen=True", "frozen=False"),
    (S + "model.py", "known |= set(step.extract)", "pass"),
    (S + "model.py", "if ref not in known:", "if False:"),
    (S + "model.py", "if step.name in seen_names:", "if False:"),
    (S + "model.py", 'if not v.startswith("/")', "if False"),
    (S + "model.py", "if name not in allowed and getattr(self, name):", "if False:"),
    (S + "model.py", "if not getattr(self, name):", "if False:"),
    (S + "model.py", '"smoke": "per-vu-iterations"', '"smoke": "constant-vus"'),
    (
        S + "model.py",
        "parse_threshold(key, expression)\n        return v",
        "pass\n        return v",
    ),
    (
        S + "model.py",
        "for v in value.values() for s in _strings(v)]",
        "for v in [] for s in _strings(v)]",
    ),
    (S + "model.py", 'if self.source == "body":', 'if self.source != "body":'),
    (S + "loader.py", "node.start_mark.line + 1", "node.start_mark.line"),
    (S + "loader.py", 'removeprefix("Value error, ")', "strip()"),
    (S + "loader.py", "isinstance(data, dict)", "True"),
    ("src/perfsurge/cli.py", "return 1\n    print", "return 0\n    print"),
    ("src/perfsurge/cli.py", "return 2", "return 1"),
]


def main() -> int:
    survivors = 0
    for rel, old, new in MUTANTS:
        path = ROOT / rel
        original = path.read_text()
        if original.count(old) != 1:
            print(f"BAD MUTANT (pattern not unique/found): {rel}: {old!r}")
            return 2
        path.write_text(original.replace(old, new))
        try:
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"],
                cwd=ROOT,
                capture_output=True,
            )
        finally:
            path.write_text(original)
        killed = result.returncode != 0
        survivors += not killed
        print(f"{'killed  ' if killed else 'SURVIVED'} {rel}: {old!r} -> {new!r}")
    print(f"\n{len(MUTANTS) - survivors}/{len(MUTANTS)} mutants killed")
    return 1 if survivors else 0


if __name__ == "__main__":
    raise SystemExit(main())
