"""Poor-man's mutation testing: break the source one way at a time; the suite must notice.

Run:  python tools/mutation_check.py     (exit 1 if any mutant survives)
"""

from __future__ import annotations

import os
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
        "for k, v in value.items() for s in",
        "for k, v in {}.items() for s in",
    ),
    (S + "model.py", 'if self.source == "body":', 'if self.source != "body":'),
    (S + "loader.py", "node.start_mark.line + 1", "node.start_mark.line"),
    (S + "loader.py", 'removeprefix("Value error, ")', "strip()"),
    (S + "loader.py", "isinstance(data, dict)", "True"),
    (S + "model.py", "*_strings(k), *_strings(v)", "*_strings(v)"),
    (S + "model.py", "*req.headers, *req.headers.values()", "*req.headers.values()"),
    (S + "model.py", "if parts.query or parts.fragment:", "if False:"),
    (S + "model.py", 'if parts.path.endswith("/"):', "if False:"),
    (S + "model.py", "_ = parts.port", "pass"),
    (S + "threshold.py", "if any(name == seen for seen, _ in tags):", "if False:"),
    ("src/perfsurge/cli.py", "(OSError, UnicodeDecodeError)", "OSError"),
    ("src/perfsurge/cli.py", "return 1\n    print", "return 0\n    print"),
    ("src/perfsurge/cli.py", "return 2", "return 1"),
]


PYTEST = [sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"]
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}  # no stale .pyc between same-second rewrites


def main() -> int:
    # A mutant only counts as killed if pytest reports *test failures* (exit 1). Any other
    # non-zero code (collection error, missing dependency...) means the harness is broken.
    baseline = subprocess.run(PYTEST, cwd=ROOT, env=ENV, capture_output=True)
    if baseline.returncode != 0:
        print("baseline test run failed; fix the suite before mutation testing")
        return 2
    survivors = 0
    for rel, old, new in MUTANTS:
        path = ROOT / rel
        original = path.read_text()
        if original.count(old) != 1:
            print(f"BAD MUTANT (pattern not unique/found): {rel}: {old!r}")
            return 2
        path.write_text(original.replace(old, new))
        try:
            result = subprocess.run(PYTEST, cwd=ROOT, env=ENV, capture_output=True)
        finally:
            path.write_text(original)
        if result.returncode not in (0, 1):
            print(f"HARNESS ERROR (pytest exit {result.returncode}): {rel}: {old!r}")
            return 2
        killed = result.returncode == 1
        survivors += not killed
        print(f"{'killed  ' if killed else 'SURVIVED'} {rel}: {old!r} -> {new!r}")
    print(f"\n{len(MUTANTS) - survivors}/{len(MUTANTS)} mutants killed")
    return 1 if survivors else 0


if __name__ == "__main__":
    raise SystemExit(main())
