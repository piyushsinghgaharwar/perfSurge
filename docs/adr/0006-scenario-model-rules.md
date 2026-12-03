# ADR-0006: Scenario model rules (strict, templates imply executors, checked references)

**Status:** Accepted · 2026-12-02

## Context
ADR-0004 makes the YAML scenario the contract between the UI, CLI, CI and engine. The first draft in the design doc left four things open: how `template` relates to `executor`, where `${user}`-style variables come from, what a threshold key means, and what duration syntax is allowed. A load test that silently ignores a mistake is worse than one that fails to start, so the rules need to be strict and written down.

## Decision
- **Unknown keys are errors.** A typo such as `thresold:` must not silently disable a pass/fail check.
- **A template is an intent label that implies an executor** when none is given (`smoke` → `per-vu-iterations`, everything else → `ramping-arrival-rate`, the open model of ADR-0003). An explicit `executor` always wins. Templates do not generate stages yet; that is a UI feature (M3).
- **Each executor requires specific fields and rejects the others** (e.g. `constant-vus` needs `vus` and `duration`, and rejects `rate`).
- **Variables are declared.** `${name}` may only refer to a key under `variables:` or to a value extracted by an *earlier* step. A reference to anything else fails validation, so a broken correlation is caught before load is generated.
- **Durations** are one positive integer plus one unit: `ms`, `s`, `m` or `h`. `1m30s` and `1.5m` are rejected so each duration has one spelling.
- **Thresholds** are `metric` or `metric{tag:value,...}` mapped to expressions `<aggregation> <op> <value>`. Metrics are a closed set, aggregations must suit the metric (`rate` only for `http_req_failed`, percentiles only for durations), and duration values are normalised to milliseconds (a bare number means ms).
- **Validation reports problems with a field path and, for files, a line number.** Field-level errors are all reported together; the cross-field checks (workload rules, step references, threshold expressions) stop at the first problem they find, and only run once the fields themselves are valid.

## Alternatives considered
- *Ignore unknown keys* (more forward-compatible): rejected, because the safety cost outweighs the compatibility gain at this stage. We can relax it with a schema version later.
- *Templates that expand to full stage lists now*: defers to the UI work, where we know what users want to tweak.

## Consequences
Scenario files are stricter than most tools', which will occasionally frustrate users; the error messages must therefore be good. The metric set is closed, so adding a metric is a code change. Variable checking is static, so values created at runtime by Python hooks will need a declaration mechanism when hooks land.

## Amendment · 2026-12-03
Review of the first implementation tightened three rules, all in the same spirit (a mistake must fail validation, not run):
- **Duplicate keys are errors**, reported at the second occurrence. YAML would otherwise keep the last one and silently drop, say, a whole `thresholds:` block. YAML merge keys (`<<: *base`) may still be overridden.
- **`${...}` is only allowed in request paths, headers and bodies.** In `target`, `variables` values and extractor names nothing could resolve it, so it is rejected instead of being used literally.
- **Self-referencing anchors and extreme nesting are reported as problems**, not crashes (request bodies are limited to 100 levels).
