# perfSurge Playbook: Feature Design (ideation)

| | |
|---|---|
| **Status** | Ideation |
| **Author** | Piyush Gaharwar |

## Why

Most tools assume you already know *what* to test and *what "good" looks like*. Most teams don't.
The Playbook builds performance-engineering practice into the product, so perfSurge doesn't just run
tests but helps teams run the **right** tests against the **right** targets.

## Three layers

### 1. Learn (static content)
Markdown articles versioned in [`docs/playbook/`](../playbook/). The same files render on GitHub, in the
UI and on a docs site. Topics:

- Why performance requirements come first
- Deriving SLIs, SLOs and error budgets from business requirements
- Workload modelling: open vs closed models, think time, pacing, production log analysis
- Choosing a test type: smoke, load, stress, spike, soak, breakpoint
- Reading results: percentiles, coordinated omission, why averages lie
- Designing for performance: budgets per hop, caching, backpressure, timeouts and retries, capacity planning
- Performance in the SDLC: shift-left, CI gates, production validation
- Test environment fidelity and data management

### 2. Do (interactive tools)
| Tool | Input | Output |
|---|---|---|
| **Requirements questionnaire** | Business context: users, peak events, journeys, growth | A requirements doc draft with gaps flagged |
| **SLO wizard** | Journeys, user expectations, current production metrics | SLIs, SLO targets, error budget, alert burn rates |
| **Capacity calculator** | Daily volume, peak factor, response time | Target RPS and concurrency (via Little's Law), with the formula shown |
| **Latency budget planner** | End-to-end SLO + service call graph | Per-hop budgets, highlighting hops that can't fit |
| **Test plan generator** | Answers from all of the above | A scenario YAML + test plan document, ready to run |

### 3. Nudge (contextual guidance)
Best practice appears where the decision is made, not on a separate page:
- Choosing **constant VUs** for an SLO test → "Closed models under-report latency when the system slows
  down. Consider an arrival-rate executor."
- Running a test with **no thresholds** → "Without pass/fail criteria, this test can't fail. Add an SLO?"
- Results with **generator CPU > 80%** → "Your load generator may be the bottleneck."
- Report shows **mean only** → explain why p95/p99 matter.

## Content model
Each article has front-matter (`id`, `title`, `level`, `related_features`) so the UI can link from
any screen to the relevant guidance. Nudges are rule definitions (condition → message → article link)
evaluated against scenario configs and run results.

## Milestone
Static articles grow from M0 onwards. The interactive tools and nudges ship in **M7**, on top of the
controller and UI from M3.
