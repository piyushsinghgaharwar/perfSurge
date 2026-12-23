# ADR-0009: HTTP step runner, metrics semantics and `perfsurge run`

**Status:** Accepted · 2026-12-23

## Context
This milestone makes a scenario actually send traffic. Several behaviours have to be decided once and kept stable, because thresholds, reports and CI exit codes depend on them.

## Decision

**One iteration is one fresh user.**
- Steps run in order with a fresh copy of `variables`. There is no cookie jar: a cookie only travels if a step extracts it and sends it explicitly, so iterations can never share a session by accident.
- **A step fails** on a transport error, a timeout (30 s per request), or HTTP status ≥ 400. **The iteration stops** at the first failure, because later steps depend on earlier ones. A value that cannot be extracted also stops the iteration, although the request itself counts as successful.
- Every failure is counted by reason (`checkout: HTTP 503`, `login: timeout`) and printed in the summary.

**Substitution and extraction.**
- A JSON string that is exactly `"${name}"` keeps the value's type (an extracted integer id stays an integer). Anywhere else values are embedded as text, with non-strings written as JSON. In paths, substituted values are percent-encoded so they cannot change the URL's shape.
- `jsonpath` supports `$`, `.name` and `[index]` only. Anything else fails validation rather than being half-supported.

**Metrics.**
- `http_req_duration` runs from sending the request to reading the whole body. It is recorded **for successful requests only**; failures go to `http_req_failed`. Requests are tagged `endpoint` (step name) and `method`.
- `iteration_duration` comes from the executor. For arrival-rate executors it runs from the *scheduled* start (ADR-0003); for `per-vu-iterations` from the actual start, and the summary says which.
- **A threshold with no matching data fails**, so a typo in a tag value cannot silently pass a gate. `iteration_duration` has no tags, so tag selectors on it are a validation error.

**Executors.** `per-vu-iterations` (closed model, behind the `smoke` template), `constant-arrival-rate` and `ramping-arrival-rate` are supported. `constant-vus` and `ramping-vus` are refused with a clear message until they are implemented. `--max-in-flight` (default 1000) bounds arrival-rate concurrency; drops make the run an invalid measurement (ADR-0008).

**Exit codes.** `0` success · `1` invalid scenario · `2` cannot run (unreadable file, unsupported executor, interrupted) · `3` thresholds failed or the measurement is invalid (drops with thresholds defined). A run without thresholds exits `0` whatever happened, and prints no verdict.

## Alternatives considered
- *Continue the iteration after a failed step (k6 style):* produces cascades of misleading failures (every later step fails with 401). Stopping keeps one root cause per failed iteration.
- *Record durations of failed responses:* fast 503s would make latency look better during an outage.
- *A full JSONPath library:* adds a dependency and syntax we cannot promise to support everywhere (UI, correlation engine).

## Consequences
Status codes are not configurable yet: a scenario that expects a 404 will see it as a failure. `http_req_duration` is service time per request and is not corrected for coordinated omission; `iteration_duration` on an arrival-rate executor is the corrected end-to-end number. Single process only; the multi-process engine (ADR-0002) and uvloop come next.
