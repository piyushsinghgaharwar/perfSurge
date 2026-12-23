"""HTTP step runner against a small in-process aiohttp server, one behaviour per test."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
import yaml
from aiohttp import web
from aiohttp.test_utils import TestServer

from perfsurge.engine.http import Journey, StepFailed, make_session
from perfsurge.metrics.requests import RequestMetrics, make_tags
from perfsurge.scenario import load_scenario

seen: list[dict[str, Any]] = []  # what the server received, in order


async def login(request: web.Request) -> web.Response:
    resp = web.json_response({"token": "t-1", "items": [{"id": 7}, {"id": 8}]})
    resp.headers["X-Csrf"] = "c-1"
    resp.set_cookie("sid", "s-1")
    return resp


async def echo(request: web.Request) -> web.Response:
    body = await request.json() if request.can_read_body else None
    seen.append(
        {
            "path": request.path_qs,
            "query": dict(request.query),
            "raw_path": request.raw_path,
            "segments": request.match_info.get("tail"),
            "headers": dict(request.headers),
            "body": body,
        }
    )
    return web.json_response({"ok": True})


async def status(request: web.Request) -> web.Response:
    return web.Response(status=int(request.match_info["code"]))


async def slow(request: web.Request) -> web.Response:
    await asyncio.sleep(2)
    return web.Response()


async def text(request: web.Request) -> web.Response:
    return web.Response(text="not json")


def app() -> web.Application:
    a = web.Application()
    a.router.add_post("/login", login)
    a.router.add_route("*", "/echo/{tail:.*}", echo)
    a.router.add_get("/status/{code}", status)
    a.router.add_get("/slow", slow)
    a.router.add_get("/text", text)
    return a


def run(
    steps: list[dict[str, Any]],
    *,
    iterations: int = 1,
    variables: dict[str, Any] | None = None,
    timeout_s: float = 5,
    target: str | None = None,
) -> tuple[RequestMetrics, list[BaseException | None]]:
    seen.clear()

    async def main() -> tuple[RequestMetrics, list[BaseException | None]]:
        async with TestServer(app()) as server:
            scenario = load_scenario(
                yaml.safe_dump(
                    {
                        "name": "t",
                        "target": target or f"http://{server.host}:{server.port}",
                        "variables": variables or {},
                        "workload": {"executor": "per-vu-iterations", "vus": 1, "iterations": 1},
                        "steps": steps,
                    }
                )
            )
            metrics = RequestMetrics()
            outcomes: list[BaseException | None] = []
            async with make_session(10, timeout_s=timeout_s) as session:
                journey = Journey(scenario, session, metrics)
                for _ in range(iterations):
                    try:
                        await journey()
                        outcomes.append(None)
                    except StepFailed as exc:
                        outcomes.append(exc)
            return metrics, outcomes

    return asyncio.run(main())


LOGIN = {
    "name": "login",
    "request": {"method": "POST", "path": "/login"},
    "extract": {
        "token": {"from": "body", "jsonpath": "$.token"},
        "first_id": {"from": "body", "jsonpath": "$.items[0].id"},
        "csrf": {"from": "header", "name": "x-csrf"},  # header names are case-insensitive
        "sid": {"from": "cookie", "name": "sid"},
    },
}


def test_extracted_values_flow_into_later_steps_with_types_intact() -> None:
    use = {
        "name": "use",
        "request": {
            "method": "POST",
            "path": "/echo/items/${first_id}",
            "headers": {
                "X-For-${csrf}": "1",
                "Authorization": "Bearer ${token}",
                "X-Csrf": "${csrf}",
                "Cookie": "sid=${sid}",
            },
            "json": {"id": "${first_id}", "label": "id-${first_id}"},
        },
    }
    _, outcomes = run([LOGIN, use])
    assert outcomes == [None]
    (got,) = seen
    assert got["path"] == "/echo/items/7"
    assert got["headers"]["Authorization"] == "Bearer t-1"
    assert got["headers"]["X-Csrf"] == "c-1"
    assert got["headers"]["Cookie"] == "sid=s-1"
    assert got["headers"]["X-For-c-1"] == "1"  # header names are substituted too
    assert got["body"] == {"id": 7, "label": "id-7"}  # int stays int; embedded becomes text


def test_variables_section_is_available_and_values_cannot_change_the_url_shape() -> None:
    # A value full of URL syntax must arrive as one value, not as extra segments or parameters.
    nasty = "a b/c?d&e=f#g+h%"
    step = {"name": "q", "request": {"path": "/echo/seg/${v}?q=${v}&n=1"}}
    run([step], variables={"v": nasty})
    assert seen[0]["query"] == {"q": nasty, "n": "1"}
    assert seen[0]["segments"] == f"seg/{nasty}"
    # Decoded, a %2F looks like a real `/`; the raw path proves the characters that would split
    # the segment or start the query/fragment stayed encoded. (yarl may decode `&` and `=` in a
    # path, which is equivalent there.)
    segment = seen[0]["raw_path"].split("?")[0].removeprefix("/echo/seg/")
    assert "/" not in segment and all(code in segment for code in ("%2F", "%3F", "%23"))


def test_every_request_is_recorded_with_endpoint_and_method_tags() -> None:
    step = {"name": "ping", "request": {"method": "GET", "path": "/echo/x"}}
    metrics, _ = run([step], iterations=3)
    (s,) = metrics.matching(make_tags({"endpoint": "ping", "method": "GET"}))
    assert (s.total, s.failed, s.durations_us.count) == (3, 0, 3)
    assert s.durations_us.min > 0


@pytest.mark.parametrize(
    ("code", "failed"),
    [(200, False), (302, False), (399, False), (400, True), (404, True), (503, True)],
)
def test_status_400_and_above_fails_and_stops_the_iteration(code: int, failed: bool) -> None:
    steps = [
        {"name": "s", "request": {"path": f"/status/{code}"}},
        {"name": "after", "request": {"path": "/echo/after"}},
    ]
    metrics, outcomes = run(steps)
    (s,) = metrics.matching(make_tags({"endpoint": "s"}))
    assert s.failed == int(failed)
    assert s.durations_us.count == int(not failed)  # failed responses are not latency samples
    assert (str(outcomes[0]) == f"s: HTTP {code}") if failed else outcomes == [None]
    assert len(seen) == int(not failed)  # `after` never ran when `s` failed
    assert metrics.failure_reasons == ({f"s: HTTP {code}": 1} if failed else {})


def test_timeout_is_a_failure_with_its_own_reason() -> None:
    metrics, outcomes = run([{"name": "slow", "request": {"path": "/slow"}}], timeout_s=0.2)
    assert str(outcomes[0]) == "slow: timeout"
    (s,) = metrics.matching(())
    assert (s.total, s.failed, s.durations_us.count) == (1, 1, 0)


def test_connection_error_is_a_failure_with_its_type_as_reason() -> None:
    metrics, outcomes = run(
        [{"name": "down", "request": {"path": "/x"}}],
        target="http://127.0.0.1:1",  # nothing listens on port 1
    )
    assert str(outcomes[0]).startswith("down: Client")  # e.g. ClientConnectorError
    (s,) = metrics.matching(())
    assert (s.total, s.failed, s.durations_us.count) == (1, 1, 0)


@pytest.mark.parametrize(
    ("extract", "path", "reason"),
    [
        ({"from": "body", "jsonpath": "$.nope"}, "/login", "extract v: no key 'nope'"),
        ({"from": "body", "jsonpath": "$.items[5].id"}, "/login", "extract v: no index [5]"),
        ({"from": "header", "name": "X-Missing"}, "/login", "extract v: no header 'X-Missing'"),
        ({"from": "cookie", "name": "nope"}, "/login", "extract v: no cookie 'nope'"),
        ({"from": "body", "jsonpath": "$.a"}, "/text", "extract: body is not JSON"),
    ],
)
def test_failed_extraction_stops_the_iteration_but_the_request_counts_as_ok(
    extract: dict[str, str], path: str, reason: str
) -> None:
    method = "POST" if path == "/login" else "GET"
    steps = [
        {"name": "s", "request": {"method": method, "path": path}, "extract": {"v": extract}},
        {"name": "after", "request": {"path": "/echo/after"}},
    ]
    metrics, outcomes = run(steps)
    assert str(outcomes[0]) == f"s: {reason}"
    (s,) = metrics.matching(make_tags({"endpoint": "s"}))
    assert (s.total, s.failed) == (1, 0)
    assert seen == []


def test_each_iteration_starts_fresh_no_cookies_or_values_leak() -> None:
    steps = [LOGIN, {"name": "e", "request": {"path": "/echo/x"}}]
    run(steps, iterations=2)
    assert len(seen) == 2
    assert all("Cookie" not in r["headers"] for r in seen)  # Set-Cookie was never stored


def test_no_body_is_sent_without_json() -> None:
    run([{"name": "g", "request": {"method": "DELETE", "path": "/echo/x"}}])
    assert seen[0]["body"] is None


def test_failure_reasons_are_counted_across_iterations() -> None:
    metrics, outcomes = run([{"name": "s", "request": {"path": "/status/503"}}], iterations=3)
    assert metrics.failure_reasons == {"s: HTTP 503": 3}
    assert all(isinstance(o, StepFailed) for o in outcomes)
