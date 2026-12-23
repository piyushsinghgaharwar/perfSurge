"""HTTP step runner: one iteration is one fresh user running every scenario step in order.

Semantics (ADR-0009):
* A request **fails** on a transport error, a timeout or HTTP status >= 400; the iteration then
  stops, because later steps depend on earlier ones. A value that cannot be extracted also
  stops the iteration (the request itself still counts as successful).
* `http_req_duration` runs from sending the request to reading the whole body, and is recorded
  for successful requests only. Every request is tagged `endpoint` (step name) and `method`.
* No cookie jar: a cookie only travels if a step extracts it and sends it explicitly, so one
  iteration's session can never leak into the next.
"""

from __future__ import annotations

import json
import time
from typing import Any

import aiohttp

from perfsurge.engine.substitute import substitute_json, substitute_path, substitute_text
from perfsurge.metrics.requests import RequestMetrics
from perfsurge.scenario.jsonpath import Path, compile_jsonpath, evaluate_jsonpath
from perfsurge.scenario.model import Extractor, Scenario, Step

REQUEST_TIMEOUT_S = 30.0


class StepFailed(Exception):
    def __init__(self, step: str, reason: str) -> None:
        super().__init__(f"{step}: {reason}")


def make_session(
    max_connections: int, timeout_s: float = REQUEST_TIMEOUT_S
) -> aiohttp.ClientSession:
    return aiohttp.ClientSession(
        connector=aiohttp.TCPConnector(limit=max_connections),
        cookie_jar=aiohttp.DummyCookieJar(),
        timeout=aiohttp.ClientTimeout(total=timeout_s),
    )


class Journey:
    def __init__(
        self, scenario: Scenario, session: aiohttp.ClientSession, metrics: RequestMetrics
    ) -> None:
        self._scenario = scenario
        self._session = session
        self._metrics = metrics
        self._paths: dict[tuple[str, str], Path] = {
            (step.name, name): compile_jsonpath(ex.jsonpath)
            for step in scenario.steps
            for name, ex in step.extract.items()
            if ex.jsonpath is not None
        }

    async def __call__(self) -> None:
        variables: dict[str, Any] = dict(self._scenario.variables)
        for step in self._scenario.steps:
            try:
                await self._run(step, variables)
            except StepFailed as exc:
                self._metrics.failure_reasons[str(exc)] += 1
                raise

    async def _run(self, step: Step, variables: dict[str, Any]) -> None:
        req = step.request
        url = self._scenario.target + substitute_path(req.path, variables)
        headers = {
            substitute_text(k, variables): substitute_text(v, variables)
            for k, v in req.headers.items()
        }
        body = substitute_json(req.json_body, variables) if req.json_body is not None else None
        tags = {"endpoint": step.name, "method": req.method}

        began = time.perf_counter_ns()
        try:
            async with self._session.request(req.method, url, headers=headers, json=body) as resp:
                payload = await resp.read()
        except TimeoutError:  # checked first: aiohttp's timeout errors are also ClientErrors
            self._metrics.record(tags, duration_us=None, failed=True)
            raise StepFailed(step.name, "timeout") from None
        except aiohttp.ClientError as exc:
            self._metrics.record(tags, duration_us=None, failed=True)
            raise StepFailed(step.name, type(exc).__name__) from None
        elapsed_us = (time.perf_counter_ns() - began) // 1000

        failed = resp.status >= 400
        self._metrics.record(tags, duration_us=elapsed_us, failed=failed)
        if failed:
            raise StepFailed(step.name, f"HTTP {resp.status}")

        document: Any = None
        for name, ex in step.extract.items():
            if ex.source == "body" and document is None:
                try:
                    document = json.loads(payload)
                except ValueError:
                    raise StepFailed(step.name, f"extract {name}: body is not JSON") from None
            variables[name] = self._extract(step.name, name, ex, resp, document)

    def _extract(
        self,
        step: str,
        name: str,
        ex: Extractor,
        resp: aiohttp.ClientResponse,
        document: Any,
    ) -> Any:
        if ex.source == "body":
            try:
                return evaluate_jsonpath(self._paths[(step, name)], document)
            except LookupError as exc:
                raise StepFailed(step, f"extract {name}: {exc.args[0]}") from None
        assert ex.name is not None  # guaranteed by Extractor validation
        if ex.source == "header":
            value = resp.headers.get(ex.name)
        else:
            morsel = resp.cookies.get(ex.name)
            value = morsel.value if morsel is not None else None
        if value is None:
            raise StepFailed(step, f"extract {name}: no {ex.source} {ex.name!r}")
        return value
