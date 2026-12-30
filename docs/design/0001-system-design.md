# perfSurge: System Design

| | |
|---|---|
| **Status** | Draft, living document |
| **Author** | Piyush Gaharwar |
| **Last updated** | 2026-12-02 |

## 1. Problem

Engineering teams have mature tools for generating load, but performance work still goes wrong in
three predictable places:

1. **Before the test.** No requirements, no SLOs, and workload models that don't match production
   ("let's try 1,000 users").
2. **While scripting.** Dynamic values (tokens, CSRF, IDs) must be correlated by hand, which is slow
   and fragile, so teams end up testing a single cached GET endpoint.
3. **After the test.** Averages hide tail latency, closed-loop tools suffer from coordinated omission,
   and results can't be traced back to a backend cause.

## 2. Goals

- **G1. Trustworthy measurement.** Accurate percentiles, an open workload model, and self-benchmarks
  that show the generator isn't the bottleneck.
- **G2. Easy to start, deep when needed.** UI and YAML for most engineers; a Python DSL and plugins for
  power users. A first correlated test should take under 10 minutes from an OpenAPI or HAR file.
- **G3. Guided practice.** Encode performance-engineering best practice (requirements → SLOs → workload
  model → test plan) into the product itself (the Playbook).
- **G4. Runs anywhere.** One engine for laptop, CI, on-prem agents and cloud agents.
- **G5. Observability-native.** Results flow into Prometheus/OTLP/Grafana and link to backend traces.

## 3. Non-goals (for now)

- Beating k6 or Gatling on raw requests per second per core. We aim for *good enough and honest*.
- Browser-based (real browser) load testing.
- A hosted SaaS offering.

## 4. Users and core journeys

| Persona | Journey |
|---|---|
| **Feature engineer** | Imports OpenAPI → picks endpoint → applies "Load" template → sees p95 vs SLO → done |
| **Performance engineer** | Records HAR → reviews correlation suggestions → builds multi-step scenario → runs breakpoint test on 5 agents → correlates with traces |
| **Release / CI owner** | `perfsurge run scenario.yaml --baseline main` in a pipeline → build fails on SLO breach or regression |
| **Engineering lead** | Uses the Playbook SLO wizard to agree targets with product *before* building |

## 5. Architecture

```
UI (React)  ──REST/WS──▶  Controller (FastAPI)  ◀──gRPC stream──  Agents  ──load──▶  SUT
                              │                                     │
                              └──── Prometheus / OTLP ◀─────────────┘
```

### 5.1 Engine (library: `perfsurge.engine`)
- **Process-per-core** workers, each running an **asyncio event loop on uvloop** (see
  [ADR-0002](../adr/0002-process-per-core-async-engine.md)).
- **Executors** decide *when* iterations start: `constant-vus`, `ramping-vus`,
  `constant-arrival-rate`, `ramping-arrival-rate`, `per-vu-iterations`.
- **Open model by default for rate-based tests.** Latency is measured from the *scheduled* start
  time, not the actual start, so a stalled system produces the large latencies it really causes
  ([ADR-0003](../adr/0003-hdr-histograms-and-open-model.md)).
- The arrival schedule (`perfsurge.engine.arrival_times`) and the latency histogram
  (`perfsurge.metrics.LatencyHistogram`) are pure, dependency-free building blocks; see
  [ADR-0007](../adr/0007-in-house-histogram-and-arrival-schedule.md).
- `perfsurge.engine.run_open_loop` runs work on that schedule, drops (never queues) at the
  in-flight cap, and records latency and start lag from the scheduled time
  ([ADR-0008](../adr/0008-open-loop-dispatcher.md)).
- `perfsurge.engine.run_scenario` runs one scenario in-process: HTTP journey (aiohttp),
  executor, threshold evaluation; `perfsurge run` prints the summary and sets the exit code
  ([ADR-0009](../adr/0009-http-runner-and-run-command.md)).
- **Protocols** behind a `Protocol` interface: HTTP/1.1 (aiohttp) first, then HTTP/2, WebSocket, gRPC.

### 5.2 Scenario model
YAML is the canonical, versionable format that the UI writes and reads. A Python DSL compiles to the
same internal model ([ADR-0004](../adr/0004-yaml-scenarios-with-python-dsl.md)).

```yaml
name: checkout-journey
target: http://localhost:8000
variables: { user: alice }  # the only other names usable as ${...} are values extracted by earlier steps
workload:
  template: load            # smoke | load | stress | spike | soak | breakpoint (implies an executor)
  executor: ramping-arrival-rate   # optional here; an explicit executor overrides the template's
  stages: [{ duration: 2m, target: 50 }, { duration: 10m, target: 50 }]
thresholds:
  http_req_duration{endpoint:checkout}: ["p(95) < 300ms"]
  http_req_failed: ["rate < 0.01"]
steps:
  - name: login
    request: { method: POST, path: /auth/login, json: { username: "${user}", password: pw } }
    extract:
      token: { from: body, jsonpath: $.access_token }
      csrf:  { from: header, name: X-CSRF-Token }
  - name: create cart
    request: { method: POST, path: /carts, headers: { Authorization: "Bearer ${token}" } }
    extract: { cart_id: { from: body, jsonpath: $.cart_id } }
```

The validation rules (strict keys, executor field requirements, variable scoping, duration and
threshold syntax) are recorded in [ADR-0006](../adr/0006-scenario-model-rules.md). Check a file with
`perfsurge validate scenario.yaml`; the implementation lives in `perfsurge.scenario`.

### 5.3 Metrics pipeline
Each worker records into **per-second HDR histograms** keyed by (metric, tags). Every second, workers
send compact deltas to the agent, which merges them and streams to the controller. The controller
merges across agents, evaluates thresholds, pushes to the UI over WebSocket and exposes the data
to Prometheus and OTLP. Raw per-second data is persisted as Parquet for reports and comparisons.

### 5.4 Correlation engine
1. Replay the recorded flow **twice**.
2. Find request values that **differ between replays** and also **appear in an earlier response**
   (body, header, cookie, redirect URL).
3. Rank candidates with a rule library (JWT, OAuth, CSRF, UUIDs, numeric IDs) and propose extractor and
   substitution pairs.
4. The engineer accepts or rejects them in the UI, and a debug run verifies the journey end to end.

### 5.5 Distributed agents
Agents **dial out** to the controller over a bidirectional gRPC stream: register (labels, region,
capacity) → receive plan slice → stream metrics → heartbeat. If the controller loses an agent, the
run is aborted or rebalanced according to policy ([ADR-0005](../adr/0005-agents-dial-out-over-grpc.md)).

### 5.6 Playbook
Static guidance (Markdown, versioned in `docs/playbook/`) plus interactive tools: an SLO wizard,
capacity calculators (Little's Law, peak factor) and a test-plan generator. See
[0002-playbook.md](0002-playbook.md).

## 6. Quality strategy for perfSurge itself
- Unit and property-based tests (hypothesis) for schedulers, histogram merges and extractors.
- An integration suite against the demo target, covering every planted bottleneck.
- **Self-benchmarks in CI** compared against a stored baseline. A PR fails if generator throughput
  or scheduling accuracy regresses beyond tolerance.
- Strict typing (mypy), linting (ruff), and Playwright for the UI.

## 7. Risks

| Risk | Mitigation |
|---|---|
| Python throughput ceiling | Process-per-core + uvloop; keep the hot path isolated so a Rust core (PyO3) can replace it later |
| Generator saturation silently skews results | Agent CPU and event-loop lag are first-class metrics; warn when they exceed limits |
| Correlation false positives | Suggestions are never auto-applied without review; debug run diff |
| Scope creep | Each milestone ships a usable slice; the engine and CLI come before the UI |
