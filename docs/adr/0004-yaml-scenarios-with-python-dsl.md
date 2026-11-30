# ADR-0004: YAML scenarios as the canonical format, with a Python DSL

**Status:** Accepted · 2026-11-30

## Context
The UI needs a format it can both generate and edit. CI needs something diff-friendly. Power users need loops, custom logic and plugins.

## Decision
**YAML** (validated by Pydantic models with a published JSON Schema) is the canonical scenario format, used by the UI, CLI and CI. A **Python DSL** compiles to the same internal model for advanced cases. Custom logic plugs in through Python hooks.

## Consequences
One internal model, two authoring styles. Python-only features can't round-trip back to the UI, so the UI shows those scenarios as read-only.
