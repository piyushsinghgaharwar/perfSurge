"""Poor-man's mutation testing: break the source one way at a time; the suite must notice.

Run:  python tools/mutation_check.py                          all mutants (exit 1 if any survives)
      python tools/mutation_check.py engine/http report       mutants in files matching any text
      python tools/mutation_check.py --changed-since origin/main   mutants in files changed since REF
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
        "result.start_lag_us.record(elapsed_us(scheduled, loop.time()))",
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
        "result.latency_us.record(elapsed_us(scheduled, loop.time()))",
        "result.latency_us.record(elapsed_us(start, loop.time()))",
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
    # http runner stage
    ("src/perfsurge/scenario/jsonpath.py", "pos = match.end()", "pos = len(expression)"),
    (
        "src/perfsurge/engine/http.py",
        'if any(ex.source == "body" for ex in step.extract.values()):',
        "if False:",
    ),
    (
        "src/perfsurge/report.py",
        '"PASSED"\n            if report.passed',
        '"PASSED"\n            if True',
    ),
    ("src/perfsurge/scenario/jsonpath.py", 'if not expression.startswith("$"):', "if False:"),
    (
        "src/perfsurge/scenario/jsonpath.py",
        "_SEGMENT.match(expression, pos)",
        "_SEGMENT.search(expression, pos)",
    ),
    (
        "src/perfsurge/scenario/jsonpath.py",
        'r"\\.([A-Za-z_][\\w-]*)|\\[(-?\\d+)\\]"',
        'r"\\.([A-Za-z_][\\w-]*)|\\[(\\d+)\\]"',
    ),
    (
        "src/perfsurge/scenario/jsonpath.py",
        "if not isinstance(value, dict) or segment not in value:",
        "if segment not in value:",
    ),
    (
        "src/perfsurge/scenario/jsonpath.py",
        "if not isinstance(value, list) or not -len(value) <= segment < len(value):",
        "if not isinstance(value, list) or not 0 <= segment < len(value):",
    ),
    (
        "src/perfsurge/scenario/jsonpath.py",
        "if not isinstance(value, list) or not -len(value) <= segment < len(value):",
        "if not isinstance(value, list) or not -len(value) <= segment <= len(value):",
    ),
    (
        "src/perfsurge/scenario/jsonpath.py",
        "if not isinstance(value, list) or not -len(value) <= segment < len(value):",
        "if not -len(value) <= segment < len(value):",
    ),
    (
        "src/perfsurge/scenario/model.py",
        "            compile_jsonpath(self.jsonpath)\n",
        "            pass\n",
    ),
    (
        "src/perfsurge/engine/substitute.py",
        "return value if isinstance(value, str) else json.dumps(value)",
        "return str(value)",
    ),
    (
        "src/perfsurge/engine/substitute.py",
        'quote(_as_text(variables[m[1]]), safe="")',
        "quote(_as_text(variables[m[1]]))",
    ),
    (
        "src/perfsurge/engine/substitute.py",
        'quote(_as_text(variables[m[1]]), safe="")',
        "_as_text(variables[m[1]])",
    ),
    (
        "src/perfsurge/engine/substitute.py",
        "whole = _REF.fullmatch(value)",
        "whole = _REF.match(value)",
    ),
    (
        "src/perfsurge/engine/substitute.py",
        "return variables[whole[1]] if whole else substitute_text(value, variables)",
        "return substitute_text(value, variables)",
    ),
    (
        "src/perfsurge/engine/substitute.py",
        "substitute_text(k, variables) if isinstance(k, str) else k",
        "k",
    ),
    (
        "src/perfsurge/engine/substitute.py",
        "return [substitute_json(v, variables) for v in value]",
        "return value",
    ),
    (
        "src/perfsurge/metrics/requests.py",
        "return tuple(sorted(tags.items()))",
        "return tuple(tags.items())",
    ),
    (
        "src/perfsurge/metrics/requests.py",
        "        if failed:\n            series.failed += 1\n        elif",
        "        if failed:\n            pass\n        elif",
    ),
    (
        "src/perfsurge/metrics/requests.py",
        "        elif duration_us is not None:",
        "        if duration_us is not None:",
    ),
    ("src/perfsurge/metrics/requests.py", "wanted.issubset(tags)", "wanted.issuperset(tags)"),
    (
        "src/perfsurge/metrics/evaluate.py",
        "return hist.percentile(t.percentile) / 1000",
        "return hist.percentile(t.percentile)",
    ),
    (
        "src/perfsurge/metrics/evaluate.py",
        '{"avg": hist.mean, "min": hist.min, "max": hist.max}',
        '{"avg": hist.mean, "min": hist.max, "max": hist.max}',
    ),
    (
        "src/perfsurge/metrics/evaluate.py",
        "return _duration_ms(iterations_us, t) if iterations_us.count else None",
        "return _duration_ms(iterations_us, t) if iterations_us.count else 0.0",
    ),
    (
        "src/perfsurge/metrics/evaluate.py",
        "            merged.merge(s.durations_us)\n",
        "            merged = s.durations_us\n",
    ),
    (
        "src/perfsurge/metrics/evaluate.py",
        "return _duration_ms(merged, t) if merged.count else None",
        "return _duration_ms(merged, t) if merged.count else 0.0",
    ),
    (
        "src/perfsurge/metrics/evaluate.py",
        "    if total == 0:\n        return None",
        "    if total == 0:\n        return 0.0",
    ),
    (
        "src/perfsurge/metrics/evaluate.py",
        "return sum(s.failed for s in series) / total",
        "return sum(s.failed for s in series)",
    ),
    (
        "src/perfsurge/metrics/evaluate.py",
        "observed is not None and t.passes(observed)",
        "observed is None or t.passes(observed)",
    ),
    (
        "src/perfsurge/scenario/threshold.py",
        'if metric == "iteration_duration" and key_match["tags"]:',
        "if False:",
    ),
    (
        "src/perfsurge/engine/http.py",
        "cookie_jar=aiohttp.DummyCookieJar(),",
        "cookie_jar=aiohttp.CookieJar(unsafe=True),",
    ),
    ("src/perfsurge/engine/http.py", "self._metrics.failure_reasons[str(exc)] += 1", "pass"),
    (
        "src/perfsurge/engine/http.py",
        "url = self._scenario.target + substitute_path(req.path, variables)",
        "url = self._scenario.target + substitute_text(req.path, variables)",
    ),
    (
        "src/perfsurge/engine/http.py",
        "substitute_text(k, variables): substitute_text(v, variables)",
        "k: substitute_text(v, variables)",
    ),
    (
        "src/perfsurge/engine/http.py",
        "body = substitute_json(req.json_body, variables) if req.json_body is not None else None",
        "body = req.json_body",
    ),
    (
        "src/perfsurge/engine/http.py",
        '            raise StepFailed(step.name, "timeout") from None',
        '            raise StepFailed(step.name, "ClientError") from None',
    ),
    (
        "src/perfsurge/engine/http.py",
        "        except TimeoutError:  # checked first",
        "        except ZeroDivisionError:  # checked first",
    ),
    (
        "src/perfsurge/engine/http.py",
        '            self._metrics.record(tags, duration_us=None, failed=True)\n            raise StepFailed(step.name, "timeout")',
        '            raise StepFailed(step.name, "timeout")',
    ),
    (
        "src/perfsurge/engine/http.py",
        "            self._metrics.record(tags, duration_us=None, failed=True)\n            raise StepFailed(step.name, type(exc).__name__)",
        "            raise StepFailed(step.name, type(exc).__name__)",
    ),
    ("src/perfsurge/engine/http.py", "failed = resp.status >= 400", "failed = resp.status > 400"),
    (
        "src/perfsurge/engine/http.py",
        '        if failed:\n            raise StepFailed(step.name, f"HTTP {resp.status}")',
        "        if False:\n            pass",
    ),
    (
        "src/perfsurge/engine/http.py",
        "value = resp.headers.get(ex.name)",
        "value = resp.cookies.get(ex.name)",
    ),
    (
        "src/perfsurge/engine/http.py",
        "value = morsel.value if morsel is not None else None",
        "value = morsel",
    ),
    (
        "src/perfsurge/engine/http.py",
        "        if value is None:\n            raise StepFailed",
        "        if False:\n            raise StepFailed",
    ),
    (
        "src/perfsurge/engine/http.py",
        "variables: dict[str, Any] = dict(self._scenario.variables)",
        'variables: dict[str, Any] = self._vars if hasattr(self, "_vars") else (self.__dict__.setdefault("_vars", dict(self._scenario.variables)))',
    ),
    (
        "src/perfsurge/engine/closed_loop.py",
        "if vus < 1 or iterations < 1:",
        "if vus < 0 or iterations < 0:",
    ),
    ("src/perfsurge/engine/closed_loop.py", "for _ in range(iterations):", "for _ in range(1):"),
    (
        "src/perfsurge/engine/closed_loop.py",
        "        for _ in range(vus):\n",
        "        for _ in range(1):\n",
    ),
    ("src/perfsurge/engine/closed_loop.py", "began = loop.time()", "began = 0.0"),
    (
        "src/perfsurge/engine/closed_loop.py",
        "                result.failed += 1",
        "                pass",
    ),
    (
        "src/perfsurge/engine/run.py",
        "return self.valid_measurement and all(o.passed for o in self.outcomes)",
        "return all(o.passed for o in self.outcomes)",
    ),
    (
        "src/perfsurge/engine/run.py",
        "        if not self.outcomes:\n            return True",
        "        if not self.outcomes:\n            return False",
    ),
    ("src/perfsurge/engine/run.py", "return self.iterations.dropped == 0", "return True"),
    ("src/perfsurge/engine/run.py", "if executor not in SUPPORTED_EXECUTORS:", "if False:"),
    ("src/perfsurge/engine/run.py", "start_rate = workload.rate", "start_rate = 0.0"),
    (
        "src/perfsurge/engine/run.py",
        "stages = [RateStage(parse_duration_ms(workload.duration) / 1000, workload.rate)]",
        "stages = [RateStage(parse_duration_ms(workload.duration) / 100, workload.rate)]",
    ),
    (
        "src/perfsurge/engine/run.py",
        "RateStage(s.duration_ms / 1000, s.target)",
        "RateStage(s.duration_ms / 500, s.target)",
    ),
    (
        "src/perfsurge/engine/run.py",
        'return self.scenario.workload.resolved_executor != "per-vu-iterations"',
        "return True",
    ),
    (
        "src/perfsurge/report.py",
        "f\"  latency ({'from schedule' if report.open_model else 'from actual start'})  \"",
        "f\"  latency ({'from schedule'})  \"",
    ),
    (
        "src/perfsurge/report.py",
        "if it.start_lag_us.count and it.start_lag_us.percentile(99) > START_LAG_BUDGET_US:",
        "if False:",
    ),
    ("src/perfsurge/report.py", "    if it.dropped:\n", "    if False:\n"),
    ("src/perfsurge/report.py", "if not report.open_model and report.outcomes:", "if False:"),
    (
        "src/perfsurge/report.py",
        "f\"  {'pass' if o.passed else 'FAIL'}  {key}",
        "f\"  {'pass'}  {key}",
    ),
    ("src/perfsurge/cli.py", "return 0 if report.passed else 3", "return 0"),
    (
        "src/perfsurge/cli.py",
        '    except UnsupportedExecutor as exc:\n        print(f"perfsurge: {exc}", file=sys.stderr)\n        return 2',
        '    except UnsupportedExecutor as exc:\n        print(f"perfsurge: {exc}", file=sys.stderr)\n        return 3',
    ),
    ("src/perfsurge/cli.py", "    if max_in_flight < 1:", "    if max_in_flight < 0:"),
    (
        "src/perfsurge/cli.py",
        "report = asyncio.run(run_scenario(scenario, max_in_flight=max_in_flight))",
        "report = asyncio.run(run_scenario(scenario))",
    ),
    ("src/perfsurge/cli.py", "(OSError, UnicodeDecodeError)", "OSError"),
    (
        "src/perfsurge/cli.py",
        "file=sys.stderr)\n        return 1",
        "file=sys.stderr)\n        return 0",
    ),
    (
        "src/perfsurge/cli.py",
        'cannot read {path}: {reason}", file=sys.stderr)\n        return 2',
        'cannot read {path}: {reason}", file=sys.stderr)\n        return 1',
    ),
]


PYTEST = [sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"]
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}  # no stale .pyc between same-second rewrites
TIMEOUT_S = 120  # a mutant that makes the suite hang has been detected, just slowly


def main() -> int:
    args = sys.argv[1:]
    if args[:1] == ["--changed-since"]:
        changed = subprocess.run(
            ["git", "diff", "--name-only", f"{args[1]}...HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()
        selected = [m for m in MUTANTS if m[0] in changed]
    else:
        selected = [m for m in MUTANTS if not args or any(a in m[0] for a in args)]
    # Check every pattern first: a stale pattern should fail in a second, all listed at once,
    # not after minutes of mutating whatever came before it.
    bad = [(rel, old) for rel, old, _ in selected if (ROOT / rel).read_text().count(old) != 1]
    for rel, old in bad:
        print(f"BAD MUTANT (pattern not unique/found): {rel}: {old!r}")
    if bad:
        return 2
    # A mutant only counts as killed if pytest reports *test failures* (exit 1). Any other
    # non-zero code (collection error, missing dependency...) means the harness is broken.
    baseline = subprocess.run(PYTEST, cwd=ROOT, env=ENV, capture_output=True)
    if baseline.returncode != 0:
        print("baseline test run failed; fix the suite before mutation testing")
        return 2
    survivors = 0
    for rel, old, new in selected:
        path = ROOT / rel
        original = path.read_text()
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
    print(f"\n{len(selected) - survivors}/{len(selected)} mutants killed")
    return 1 if survivors else 0


if __name__ == "__main__":
    raise SystemExit(main())
