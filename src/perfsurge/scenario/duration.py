"""Duration strings (`500ms`, `30s`, `2m`, `1h`) used throughout scenarios.

Only a single integer-plus-unit form is accepted: `1m30s` and `1.5m` are rejected on purpose, so
that one spelling means one thing (and the UI has one format to generate).
"""

from __future__ import annotations

import re

_PATTERN = re.compile(r"(\d+)(ms|s|m|h)")
_UNIT_MS = {"ms": 1, "s": 1_000, "m": 60_000, "h": 3_600_000}


def parse_duration_ms(text: str) -> int:
    """Return `text` as whole milliseconds. Raises ValueError unless it is a positive duration."""
    match = _PATTERN.fullmatch(text)
    if match is None:
        raise ValueError(f"invalid duration {text!r}: expected e.g. 500ms, 30s, 2m or 1h")
    ms = int(match[1]) * _UNIT_MS[match[2]]
    if ms <= 0:
        raise ValueError(f"duration must be positive, got {text!r}")
    return ms
