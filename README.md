# perfSurge

> **Performance testing that teaches you to do it right.**
> A Python load-testing platform where performance, reliability and product quality are first-class citizens: from requirements and SLOs, through correlated test scripts and distributed load, to results you can trust.

[![CI](https://github.com/piyushsinghgaharwar/perfSurge/actions/workflows/ci.yml/badge.svg)](https://github.com/piyushsinghgaharwar/perfSurge/actions/workflows/ci.yml)
![Status](https://img.shields.io/badge/status-pre--alpha-orange)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

---

## Why another load-testing tool?

Locust, k6, JMeter and Gatling are excellent at **generating load**. Most failed performance
efforts don't fail at generating load, though. They fail **before** it (no requirements, no SLOs,
unrealistic workload models, broken correlation) and **after** it (misleading averages,
coordinated omission, results nobody can connect to a backend cause).

perfSurge covers the whole lifecycle:

| Stage | Typical tooling | perfSurge |
|---|---|---|
| **Define** what "fast enough" means | A wiki page, if you're lucky | Built-in **Playbook**: requirements → SLO wizard, capacity calculators, test-plan generator |
| **Script** a realistic user journey | Hand-written code, manual correlation | Import OpenAPI / HAR / Postman / cURL → **automatic correlation** of tokens, IDs and CSRF values |
| **Model** the workload | Pick a number of users | **Workload templates** (smoke, load, stress, spike, soak, breakpoint) with an **open arrival-rate model** to avoid coordinated omission |
| **Run** at scale | Bring your own distribution | **On-prem or cloud agents** that dial out to the controller, so they work through firewalls and NAT |
| **Understand** results | Aggregate tables | Live dashboards, HDR percentiles, baseline diffs, and **W3C trace propagation** so a slow request links directly to its backend trace in Grafana/Tempo |

## Architecture

```
┌────────────────────────── Web UI (React) ──────────────────────────┐
│ Playbook · Endpoint picker · Workload templates · Correlation      │
│ studio · Live dashboards · Run history & comparison · Agent fleet  │
└───────────────▲──────────────────────────────▲─────────────────────┘
                │ REST                          │ WebSocket (live metrics)
┌───────────────┴──────────────────────────────┴─────────────────────┐
│ Controller (FastAPI)                                               │
│ Scenario store · Orchestrator · Metrics aggregator · Correlation   │
│ engine · Report generator · Prometheus / OTLP exporters            │
└───────▲───────────────────────────────▲──────────────────▲─────────┘
        │ gRPC (agents dial out)         │                  │ /metrics, OTLP
┌───────┴────────┐  ┌──────────────────┐ │                  ▼
│ Agent (on-prem)│  │ Agent (cloud/K8s)│ │     Prometheus · Grafana · Tempo
│ N procs × async│  │ N procs × async  │ │
└───────┬────────┘  └────────┬─────────┘ │
        └──────── load ──────┴───────────┴──▶  System under test
```

The engine is a library, so the same scenario runs from the CLI, from CI, or from the UI across a
distributed fleet. Read the full [design doc](docs/design/0001-system-design.md) and the
[architecture decision records](docs/adr/).

## Performance budget for perfSurge itself

A load tool that can't measure itself can't be trusted to measure anything else. These budgets are
enforced by self-benchmarks in CI as the engine lands:

| Budget | Target |
|---|---|
| Throughput per generator core (HTTP/1.1 keep-alive, tiny payload) | ≥ 3,000 RPS |
| Scheduling accuracy (open model) | ≥ 99% of requests start within 1 ms of their schedule |
| Latency recording overhead | < 1 µs per sample |
| Percentile error (HDR histogram) | ≤ 0.1% (3 significant digits) |
| Metric latency, agent → live dashboard | p95 < 2 s |

## Roadmap

| | Milestone | Outcome |
|---|---|---|
| ✅ | **M0: Foundations** | Design doc, ADRs, CI, demo target service, Playbook seed content |
| ⏳ | **M1: Engine + CLI** | `perfsurge run scenario.yaml`: multi-process async engine, executors, checks, thresholds. *Done so far: scenario model and `perfsurge validate`, HDR-style latency histogram, open-model arrival schedule and dispatcher, HTTP step runner and single-process `perfsurge run`* |
| | **M2: Metrics + reports** | HDR aggregation, HTML report, baseline comparison, published self-benchmarks vs Locust and k6 |
| | **M3: Controller + UI v1** | Run from the browser: OpenAPI import, endpoint picker, templates, live charts |
| | **M4: Correlation studio** | HAR/Postman import, auto-correlation suggestions, debug runner |
| | **M5: Distributed agents** | gRPC agents, fleet view, docker-compose and Helm |
| | **M6: Observability** | Prometheus/OTLP export, Grafana dashboards and annotations, trace propagation |
| | **M7: Playbook interactive** | SLO wizard, capacity calculators, test-plan generator, contextual guidance throughout the UI |

## Try the demo target

perfSurge ships with a deliberately flawed shop API to test against. It has
[planted bottlenecks](examples/demo_target/BOTTLENECKS.md) and dynamic tokens that need
correlation.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn examples.demo_target.app:app --port 8000   # open http://localhost:8000/docs
pytest
```

## Run a scenario

Start the demo target, then run the full correlated purchase journey (login → search → cart →
checkout → order) against it:

```bash
uvicorn examples.demo_target.app:app --port 8000 &
perfsurge run examples/scenarios/smoke.yaml
```

The summary shows iterations, per-step latency, failures by reason and every threshold with its
observed value. Exit codes: `0` passed · `1` invalid scenario · `2` cannot run · `3` thresholds
failed or the measurement is invalid. See [ADR-0009](docs/adr/0009-http-runner-and-run-command.md)
for the exact semantics.

## Validate a scenario

```bash
perfsurge validate examples/scenarios/checkout.yaml
# OK: checkout-journey (2 steps, ramping-arrival-rate)
```

Errors carry the file, line and field path, e.g. `bad.yaml:20: steps[1].request.path: path must start with `/` (it is joined to `target`)`.
Exit codes: `0` valid, `1` invalid scenario, `2` file unreadable.

## The Playbook

perfSurge includes a practitioner's guide to performance engineering. The same content is
rendered in the UI and linked from the screen where each decision is made.

- [Why performance requirements come first](docs/playbook/01-why-requirements.md)
- [Deriving SLOs from requirements](docs/playbook/02-deriving-slos.md)
- [Full Playbook index](docs/playbook/README.md)

## License

[MIT](LICENSE) © Piyush Gaharwar
