"""Poor-man's mutation testing: break the source one way at a time; the suite must notice.

Run:  python tools/mutation_check.py     (exit 1 if any mutant survives)
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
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
    (S + "model.py", "*_strings(k), *_strings(v, depth + 1)", "*_strings(v, depth + 1)"),
    (S + "model.py", "*req.headers, *req.headers.values()", "*req.headers.values()"),
    (S + "model.py", "if parts.query or parts.fragment:", "if False:"),
    (S + "model.py", 'if parts.path.endswith("/"):', "if False:"),
    (S + "model.py", "_ = parts.port", "pass"),
    (S + "threshold.py", "if any(name == seen for seen, _ in tags):", "if False:"),
    # histogram
    ("src/perfsurge/metrics/histogram.py", "_SUB_BITS = 11", "_SUB_BITS = 10"),
    (
        "src/perfsurge/metrics/histogram.py",
        "- _SUB_BITS\n    return bucket",
        "- _SUB_BITS + 1\n    return bucket",
    ),
    (
        "src/perfsurge/metrics/histogram.py",
        "return ((sub + 1) << bucket) - 1",
        "return (sub << bucket)",
    ),
    (
        "src/perfsurge/metrics/histogram.py",
        "return ((sub + 1) << bucket) - 1",
        "return ((sub + 1) << bucket)",
    ),
    ("src/perfsurge/metrics/histogram.py", "if value < 0:", "if value < -1:"),
    ("src/perfsurge/metrics/histogram.py", "if count < 1:", "if False:"),
    (
        "src/perfsurge/metrics/histogram.py",
        "elif value < self._min:",
        "elif value <= self._min - 1000000000000:",
    ),
    ("src/perfsurge/metrics/histogram.py", "elif value > self._max:", "elif False:"),
    ("src/perfsurge/metrics/histogram.py", "self._sum += value * count", "self._sum += value"),
    (
        "src/perfsurge/metrics/histogram.py",
        "self._total += count\n        self._sum",
        "self._total += 1\n        self._sum",
    ),
    (
        "src/perfsurge/metrics/histogram.py",
        "self._min = min(self._min, other._min)",
        "self._min = self._min",
    ),
    (
        "src/perfsurge/metrics/histogram.py",
        "self._max = max(self._max, other._max)",
        "self._max = self._max",
    ),
    (
        "src/perfsurge/metrics/histogram.py",
        "if self._total == 0:\n            self._min, self._max = other._min, other._max",
        "if False:\n            pass",
    ),
    (
        "src/perfsurge/metrics/histogram.py",
        "        self._total += other._total\n",
        "        pass\n",
    ),
    ("src/perfsurge/metrics/histogram.py", "if not 0 < p <= 100:", "if not 0 <= p <= 100:"),
    ("src/perfsurge/metrics/histogram.py", "if not 0 < p <= 100:", "if not 0 < p < 100:"),
    (
        "src/perfsurge/metrics/histogram.py",
        "ceil(Fraction(str(p)) * self._total / 100)",
        "ceil(p * self._total / 100)",
    ),
    ("src/perfsurge/metrics/histogram.py", "if seen >= target:", "if seen > target:"),
    (
        "src/perfsurge/metrics/histogram.py",
        "return min(_highest_equivalent(key), self._max)",
        "return _highest_equivalent(key)",
    ),
    (
        "src/perfsurge/metrics/histogram.py",
        "for key in sorted(self._counts):",
        "for key in self._counts:",
    ),
    # schedule
    ("src/perfsurge/engine/schedule.py", "if self.duration_s <= 0:", "if self.duration_s < 0:"),
    ("src/perfsurge/engine/schedule.py", "if self.target_rate < 0:", "if False:"),
    ("src/perfsurge/engine/schedule.py", "if start_rate < 0:", "if False:"),
    ("src/perfsurge/engine/schedule.py", "(rate1 - rate0) / (2 * d)", "(rate1 - rate0) / d"),
    ("src/perfsurge/engine/schedule.py", "(rate0 + rate1) / 2 * d", "rate1 * d"),
    ("src/perfsurge/engine/schedule.py", "stage_total + 1e-9", "stage_total"),
    (
        "src/perfsurge/engine/schedule.py",
        "need = max(emitted + 1 - base, 0.0)",
        "need = emitted + 1",
    ),
    ("src/perfsurge/engine/schedule.py", "denom = rate0 + sqrt(", "denom = sqrt("),
    ("src/perfsurge/engine/schedule.py", "yield stage_start + min(t, d)", "yield min(t, d)"),
    ("src/perfsurge/engine/schedule.py", "yield stage_start + min(t, d)", "yield stage_start + t"),
    ("src/perfsurge/engine/schedule.py", "base = stage_total", "pass"),
    ("src/perfsurge/engine/schedule.py", "stage_start += d", "pass"),
    ("src/perfsurge/engine/schedule.py", "rate0 = rate1\n", "pass\n"),
    # review round 2: duplicate keys, recursion, unresolvable references
    ("src/perfsurge/scenario/loader.py", "if key in seen:", "if False:"),
    (
        "src/perfsurge/scenario/loader.py",
        'if key_node.tag == "tag:yaml.org,2002:merge":',
        "if False:",
    ),
    ("src/perfsurge/scenario/loader.py", "seen.add(key)", "pass"),
    (
        "src/perfsurge/scenario/loader.py",
        "yaml.load(text, Loader=_StrictLoader)",
        "yaml.safe_load(text)",
    ),
    (
        "src/perfsurge/scenario/loader.py",
        "Loader=_StrictLoader)\n    except RecursionError:",
        "Loader=_StrictLoader)\n    except KeyError:",
    ),
    ("src/perfsurge/scenario/model.py", "if depth > _MAX_BODY_DEPTH:", "if False:"),
    ("src/perfsurge/scenario/model.py", "_MAX_BODY_DEPTH = 100", "_MAX_BODY_DEPTH = 10"),
    ("src/perfsurge/scenario/model.py", "_MAX_BODY_DEPTH = 100", "_MAX_BODY_DEPTH = 100000"),
    (
        "src/perfsurge/scenario/model.py",
        "*_strings(k), *_strings(v, depth + 1)",
        "*_strings(k), *_strings(v)",
    ),
    (
        "src/perfsurge/scenario/model.py",
        "for s in _strings(v, depth + 1)]\n    return",
        "for s in _strings(v)]\n    return",
    ),
    ("src/perfsurge/scenario/model.py", 'if "${" in value:', "if False:"),
    ("src/perfsurge/scenario/model.py", '_reject_reference(v, "target")', "pass"),
    (
        "src/perfsurge/scenario/model.py",
        '_reject_reference(value, f"variable values ({key!r})")',
        "pass",
    ),
    ("src/perfsurge/scenario/model.py", '_reject_reference(v, "extractor names")', "pass"),
    # open-loop dispatcher
    (
        "src/perfsurge/engine/open_loop.py",
        "return max(0, round((end - start) * 1_000_000))",
        "return round((end - start) * 1_000_000)",
    ),
    (
        "src/perfsurge/engine/open_loop.py",
        "return max(0, round((end - start) * 1_000_000))",
        "return max(0, int((end - start) * 1_000_000))",
    ),
    ("src/perfsurge/engine/open_loop.py", "if max_in_flight < 1:", "if max_in_flight < 0:"),
    (
        "src/perfsurge/engine/open_loop.py",
        "result.start_lag_us.record(_elapsed_us(scheduled, loop.time()))",
        "pass",
    ),
    (
        "src/perfsurge/engine/open_loop.py",
        "except Exception:\n            result.failed += 1",
        "except Exception:\n            pass",
    ),
    ("src/perfsurge/engine/open_loop.py", "result.completed += 1\n", "pass\n"),
    (
        "src/perfsurge/engine/open_loop.py",
        "result.latency_us.record(_elapsed_us(scheduled, loop.time()))",
        "result.latency_us.record(_elapsed_us(start, loop.time()))",
    ),
    (
        "src/perfsurge/engine/open_loop.py",
        "        finally:\n            in_flight -= 1",
        "        finally:\n            pass",
    ),
    (
        "src/perfsurge/engine/open_loop.py",
        "scheduled = start + due",
        "scheduled = loop.time() + due",
    ),
    (
        "src/perfsurge/engine/open_loop.py",
        "if delay > 0:\n                await asyncio.sleep(delay)",
        "if False:\n                pass",
    ),
    (
        "src/perfsurge/engine/open_loop.py",
        "if in_flight >= max_in_flight:",
        "if in_flight > max_in_flight:",
    ),
    ("src/perfsurge/engine/open_loop.py", "result.dropped += 1", "pass"),
    ("src/perfsurge/engine/open_loop.py", "            in_flight += 1\n", "            pass\n"),
    (
        "src/perfsurge/engine/open_loop.py",
        "tasks.create_task(iteration(scheduled))",
        "tasks.create_task(iteration(loop.time()))",
    ),
    ("src/perfsurge/cli.py", "(OSError, UnicodeDecodeError)", "OSError"),
    ("src/perfsurge/cli.py", "return 1\n    print", "return 0\n    print"),
    ("src/perfsurge/cli.py", "return 2", "return 1"),
]


PYTEST = [sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"]
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}  # no stale .pyc between same-second rewrites
TIMEOUT_S = 120  # a mutant that makes the suite hang has been detected, just slowly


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
        began = time.monotonic()
        try:
            code = subprocess.run(
                PYTEST, cwd=ROOT, env=ENV, capture_output=True, timeout=TIMEOUT_S
            ).returncode
        except subprocess.TimeoutExpired:
            code = 1  # hung: the suite noticed, by never passing
        finally:
            path.write_text(original)
        took = time.monotonic() - began
        if code not in (0, 1):
            print(f"HARNESS ERROR (pytest exit {code}): {rel}: {old!r}")
            return 2
        killed = code == 1
        survivors += not killed
        status = "killed  " if killed else "SURVIVED"
        print(f"{status} {took:5.1f}s {rel}: {old!r} -> {new!r}", flush=True)
    print(f"\n{len(MUTANTS) - survivors}/{len(MUTANTS)} mutants killed")
    return 1 if survivors else 0


if __name__ == "__main__":
    raise SystemExit(main())
