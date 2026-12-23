"""End to end: real scenarios against the real demo target, through the engine and the CLI."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

import pytest
import yaml

from examples.demo_target.app import CHAOS
from perfsurge.cli import main
from perfsurge.engine.run import RunReport, UnsupportedExecutor, run_scenario
from perfsurge.metrics.requests import make_tags
from perfsurge.report import format_summary
from perfsurge.scenario import load_scenario

ROOT = Path(__file__).resolve().parent.parent
SMOKE = ROOT / "examples" / "scenarios" / "smoke.yaml"
STEPS = ["login", "search", "create cart", "add item", "checkout", "get order"]


def smoke_text(target: str, **workload: object) -> str:
    data = yaml.safe_load(SMOKE.read_text())
    data["target"] = target
    if workload:
        data["workload"] = workload
    return yaml.safe_dump(data, sort_keys=False)


def run(text: str, max_in_flight: int = 1000) -> RunReport:
    return asyncio.run(run_scenario(load_scenario(text), max_in_flight=max_in_flight))


def test_smoke_example_runs_the_full_correlated_journey(demo: str) -> None:
    r = run(smoke_text(demo))
    assert (r.iterations.completed, r.iterations.failed) == (3, 0)
    for step in STEPS:
        (s,) = r.requests.matching(make_tags({"endpoint": step}))
        assert (s.total, s.failed) == (3, 0), step
    assert r.requests.failure_reasons == {}
    assert [o.passed for o in r.outcomes] == [True, True]
    assert r.passed and not r.open_model


def test_constant_arrival_rate_runs_on_schedule(demo: str) -> None:
    r = run(smoke_text(demo, executor="constant-arrival-rate", rate=20, duration="1s"))
    assert (r.iterations.completed, r.iterations.failed, r.iterations.dropped) == (20, 0, 0)
    assert r.iterations.start_lag_us.count == 20
    assert r.open_model and r.passed
    assert 0.9 < r.elapsed_s < 5


def test_ramping_arrival_rate_runs(demo: str) -> None:
    r = run(
        smoke_text(demo, executor="ramping-arrival-rate", stages=[{"duration": "1s", "target": 20}])
    )
    assert r.iterations.completed == 10  # ramp 0 -> 20/s over 1s: 10 arrivals
    assert r.passed


def test_server_errors_fail_thresholds_with_reasons(demo: str) -> None:
    CHAOS.error_rate = 1.0
    r = run(smoke_text(demo))
    assert (r.iterations.completed, r.iterations.failed) == (0, 3)
    assert r.requests.failure_reasons == {"login: HTTP 503": 3}
    failed_rate, duration = r.outcomes
    assert failed_rate.observed == 1.0 and not failed_rate.passed
    assert duration.observed is None and not duration.passed  # no successful requests: no data
    assert not r.passed


def test_drops_make_the_measurement_invalid_even_if_thresholds_pass(demo: str) -> None:
    CHAOS.latency_ms = 300
    text = smoke_text(demo, executor="constant-arrival-rate", rate=20, duration="500ms")
    text = text.replace("p(95) < 1s", "p(95) < 60s")
    r = run(text, max_in_flight=2)
    assert r.iterations.dropped > 0
    assert all(o.passed for o in r.outcomes)
    assert not r.valid_measurement and not r.passed
    summary = format_summary(r)
    assert f"{r.iterations.dropped} iterations dropped" in summary
    assert summary.endswith("result: FAILED (invalid measurement)")


def test_unsupported_executor_is_refused_before_any_request(demo: str) -> None:
    with pytest.raises(UnsupportedExecutor, match="constant-vus"):
        run(smoke_text(demo, executor="constant-vus", vus=1, duration="1s"))


def test_summary_mentions_what_a_reader_needs(demo: str) -> None:
    CHAOS.error_rate = 1.0
    text = format_summary(run(smoke_text(demo)))
    assert re.search(r"^checkout-smoke · per-vu-iterations · \d+\.\d\ds$", text, re.M)
    assert "completed 0  failed 3  dropped 0" in text
    assert "latency (from actual start)  no samples" in text
    assert "3  login: HTTP 503" in text
    assert "FAIL  http_req_failed  rate <= 0  (observed 1.0000)" in text
    assert "FAIL  http_req_duration  p(95) < 1s  (observed no data)" in text
    assert "closed-model executor" in text
    assert text.endswith("result: FAILED (2 of 2 thresholds)")


def test_summary_for_a_passing_open_model_run(demo: str) -> None:
    text = format_summary(
        run(smoke_text(demo, executor="constant-arrival-rate", rate=10, duration="500ms"))
    )
    assert "latency (from schedule)  p50 " in text
    assert "start lag  p99 " in text
    assert "pass  http_req_failed  rate <= 0  (observed 0.0000)" in text
    assert "closed-model" not in text
    assert text.endswith("result: PASSED")


# --- CLI --------------------------------------------------------------------------------------


def write(tmp_path: Path, text: str) -> str:
    path = tmp_path / "s.yaml"
    path.write_text(text)
    return str(path)


def test_cli_run_passes_with_exit_0(
    demo: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["run", write(tmp_path, smoke_text(demo))]) == 0
    assert "result: PASSED" in capsys.readouterr().out


def test_cli_run_threshold_failure_is_exit_3(
    demo: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    CHAOS.error_rate = 1.0
    assert main(["run", write(tmp_path, smoke_text(demo))]) == 3
    assert "result: FAILED" in capsys.readouterr().out


def test_cli_run_invalid_measurement_is_exit_3(
    demo: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    CHAOS.latency_ms = 300
    text = smoke_text(demo, executor="constant-arrival-rate", rate=20, duration="500ms")
    assert main(["run", write(tmp_path, text), "--max-in-flight", "2"]) == 3
    out = capsys.readouterr().out
    assert "not a valid SLO measurement" in out


def test_cli_run_invalid_scenario_is_exit_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["run", write(tmp_path, "name: x\n")]) == 1
    assert "Field required" in capsys.readouterr().err


def test_cli_run_unsupported_executor_is_exit_2(
    demo: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = smoke_text(demo, executor="ramping-vus", stages=[{"duration": "1s", "target": 1}])
    assert main(["run", write(tmp_path, text)]) == 2
    assert "not supported yet" in capsys.readouterr().err


def test_cli_run_rejects_non_positive_max_in_flight(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["run", write(tmp_path, "name: x\n"), "--max-in-flight", "0"]) == 2
    assert "--max-in-flight" in capsys.readouterr().err


def test_cli_run_without_thresholds_has_no_verdict_and_exits_0(
    demo: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = yaml.safe_load(smoke_text(demo))
    del data["thresholds"]
    assert main(["run", write(tmp_path, yaml.safe_dump(data))]) == 0
    assert "result:" not in capsys.readouterr().out


def test_smoke_example_validates() -> None:
    assert main(["validate", str(SMOKE)]) == 0


def test_summary_warns_when_the_generator_starts_iterations_late() -> None:
    from perfsurge.engine.open_loop import IterationResult
    from perfsurge.metrics.requests import RequestMetrics

    scenario = load_scenario(
        smoke_text("http://h", executor="constant-arrival-rate", rate=1, duration="1s")
    )
    on_time, late = IterationResult(), IterationResult()
    on_time.start_lag_us.record_all([100] * 100)
    late.start_lag_us.record_all([100] * 98 + [5_000] * 2)  # p99 = 5ms, over the 1ms budget
    assert "saturated" not in format_summary(
        RunReport(scenario, on_time, RequestMetrics(), [], 1.0)
    )
    assert "saturated" in format_summary(RunReport(scenario, late, RequestMetrics(), [], 1.0))
