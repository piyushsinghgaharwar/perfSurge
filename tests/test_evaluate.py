from __future__ import annotations

import pytest

from perfsurge.metrics.evaluate import Outcome, evaluate
from perfsurge.metrics.histogram import LatencyHistogram
from perfsurge.metrics.requests import RequestMetrics, make_tags
from perfsurge.scenario.threshold import parse_threshold

MS = 1000


def metrics() -> RequestMetrics:
    m = RequestMetrics()
    for d in (10, 20, 30, 40):  # login: 4 ok
        m.record({"endpoint": "login", "method": "POST"}, duration_us=d * MS, failed=False)
    for d in (100, 200):  # checkout: 2 ok, 2 failed
        m.record({"endpoint": "checkout", "method": "POST"}, duration_us=d * MS, failed=False)
    m.record({"endpoint": "checkout", "method": "POST"}, duration_us=5 * MS, failed=True)
    m.record({"endpoint": "checkout", "method": "POST"}, duration_us=None, failed=True)
    return m


def outcome(key: str, expr: str, iterations: LatencyHistogram | None = None) -> Outcome:
    (o,) = evaluate([parse_threshold(key, expr)], metrics(), iterations or LatencyHistogram())
    return o


def test_record_keeps_failures_out_of_durations() -> None:
    (s,) = metrics().matching(make_tags({"endpoint": "checkout"}))
    assert (s.total, s.failed, s.durations_us.count) == (4, 2, 2)
    assert s.durations_us.max == 200 * MS  # the failed 5ms response is not a latency sample


def test_tags_are_order_independent() -> None:
    m = RequestMetrics()
    m.record({"a": "1", "b": "2"}, duration_us=1, failed=False)
    m.record({"b": "2", "a": "1"}, duration_us=1, failed=False)
    assert len(m.series) == 1


def test_selector_matches_subsets_only() -> None:
    m = metrics()
    assert len(list(m.matching(()))) == 2
    assert len(list(m.matching(make_tags({"method": "POST"})))) == 2
    assert len(list(m.matching(make_tags({"endpoint": "login", "method": "POST"})))) == 1
    assert list(m.matching(make_tags({"endpoint": "login", "method": "GET"}))) == []


def test_duration_percentile_across_all_series_in_ms() -> None:
    o = outcome("http_req_duration", "p(50) < 31ms")  # 10,20,30,40,100,200 -> rank 3 = 30ms
    assert o.observed == pytest.approx(30, rel=0.001) and o.passed  # histogram precision
    assert outcome("http_req_duration", "max < 200ms").passed is False  # 200 is not < 200


def test_duration_filtered_by_tag() -> None:
    o = outcome("http_req_duration{endpoint:checkout}", "p(95) < 150ms")
    assert o.observed == 200 and not o.passed


def test_avg_min_max() -> None:
    assert outcome("http_req_duration{endpoint:login}", "avg < 30ms").observed == 25
    assert outcome("http_req_duration{endpoint:login}", "min >= 10ms").observed == 10
    assert outcome("http_req_duration{endpoint:login}", "max <= 40ms").passed


def test_failed_rate_and_request_count() -> None:
    assert outcome("http_req_failed", "rate < 0.5").observed == pytest.approx(2 / 8)
    o = outcome("http_req_failed{endpoint:checkout}", "rate < 0.5")
    assert o.observed == 0.5 and not o.passed
    assert outcome("http_req_failed{endpoint:login}", "rate <= 0").passed
    assert outcome("http_reqs", "count >= 8").observed == 8
    assert outcome("http_reqs{endpoint:login}", "count > 4").passed is False


def test_iteration_duration_uses_the_dispatcher_histogram() -> None:
    it = LatencyHistogram()
    it.record_all([300 * MS, 500 * MS])
    o = outcome("iteration_duration", "p(100) < 400ms", it)
    assert o.observed == 500 and not o.passed


@pytest.mark.parametrize(
    ("key", "expr"),
    [
        ("http_req_duration{endpoint:chekout}", "p(95) < 1s"),  # typo: no matching series
        ("http_req_failed{endpoint:nope}", "rate < 1"),
        ("http_reqs{endpoint:nope}", "count < 10"),  # would pass vacuously on 0
        ("iteration_duration", "p(95) < 1s"),  # no iterations recorded
    ],
)
def test_no_data_fails(key: str, expr: str) -> None:
    o = outcome(key, expr)
    assert o.observed is None and o.passed is False


def test_duration_with_only_failures_is_no_data() -> None:
    m = RequestMetrics()
    m.record({"endpoint": "x"}, duration_us=None, failed=True)
    (o,) = evaluate([parse_threshold("http_req_duration", "p(95) < 1s")], m, LatencyHistogram())
    assert o.observed is None and not o.passed


def test_outcomes_keep_threshold_order() -> None:
    ts = [parse_threshold("http_reqs", "count > 0"), parse_threshold("http_req_failed", "rate < 1")]
    assert [o.threshold for o in evaluate(ts, metrics(), LatencyHistogram())] == ts
