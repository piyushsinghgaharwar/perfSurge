from __future__ import annotations

import pytest

from perfsurge.scenario.threshold import parse_threshold


def test_percentile_duration() -> None:
    t = parse_threshold("http_req_duration", "p(95) < 300ms")
    assert (t.metric, t.aggregation, t.percentile, t.op, t.value) == (
        "http_req_duration",
        "percentile",
        95.0,
        "<",
        300.0,
    )
    assert t.tags == ()


def test_percentile_bounds_are_inclusive_at_100() -> None:
    assert parse_threshold("http_req_duration", "p(100) < 1s").percentile == 100.0
    assert parse_threshold("http_req_duration", "p(0.1) < 1s").percentile == 0.1


def test_units_convert_to_ms() -> None:
    assert parse_threshold("http_req_duration", "avg < 2s").value == 2000.0
    assert parse_threshold("http_req_duration", "max <= 1m").value == 60_000.0
    assert parse_threshold("http_req_duration", "p(99) < 250").value == 250.0  # bare = ms


def test_tags_parsed_in_order() -> None:
    t = parse_threshold("http_req_duration{endpoint:checkout, method:POST}", "p(95)<300ms")
    assert t.tags == (("endpoint", "checkout"), ("method", "POST"))


def test_rate_and_count() -> None:
    assert parse_threshold("http_req_failed", "rate < 0.01").value == 0.01
    assert parse_threshold("http_reqs", "count >= 1000").op == ">="


def test_passes_respects_operator_and_boundary() -> None:
    lt = parse_threshold("http_req_duration", "p(95) < 300ms")
    le = parse_threshold("http_req_duration", "p(95) <= 300ms")
    gt = parse_threshold("http_reqs", "count > 10")
    assert lt.passes(299.9) and not lt.passes(300) and not lt.passes(301)
    assert le.passes(300) and not le.passes(300.1)
    assert gt.passes(11) and not gt.passes(10)


@pytest.mark.parametrize(
    ("key", "expr", "fragment"),
    [
        ("nope", "p(95) < 1ms", "unknown metric"),
        ("http_req_duration{", "p(95) < 1ms", "invalid threshold key"),
        ("http_req_duration{endpoint}", "p(95) < 1ms", "expected name:value"),
        ("iteration_duration{endpoint:x}", "p(95) < 1ms", "iteration_duration has no tags"),
        ("http_req_duration{a:1,a:2}", "p(95) < 1ms", "duplicate tag"),
        ("http_req_duration{:x}", "p(95) < 1ms", "expected name:value"),
        ("http_req_duration", "p(95) = 1ms", "invalid threshold"),
        ("http_req_duration", "p(95) < ", "invalid threshold"),
        ("http_req_duration", "p(0) < 1ms", "percentile must be"),
        ("http_req_duration", "p(101) < 1ms", "percentile must be"),
        ("http_req_duration", "p(1.2.3) < 1ms", "invalid percentile"),
        ("http_req_duration", "rate < 1", "cannot be applied"),
        ("http_req_failed", "p(95) < 1", "cannot be applied"),
        ("http_req_failed", "rate < 1ms", "not a duration"),
        ("http_reqs", "avg < 5", "cannot be applied"),
        ("http_req_duration", "p(95) < 1.2.3", "invalid number"),
    ],
)
def test_rejects(key: str, expr: str, fragment: str) -> None:
    with pytest.raises(ValueError, match=fragment):
        parse_threshold(key, expr)
