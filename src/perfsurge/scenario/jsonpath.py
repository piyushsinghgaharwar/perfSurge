"""The JSONPath subset used by `extract: {from: body, jsonpath: ...}`.

Supported: `$` (the whole body), `.name` and `[index]` (negative indexes count from the end),
e.g. `$.access_token`, `$[0].id`, `$.items[-1].sku`. Filters, wildcards and recursive descent
are rejected at validation time rather than half-supported: a correlation that only sometimes
works is worse than one that is refused up front.
"""

from __future__ import annotations

import re
from typing import Any

Path = tuple[str | int, ...]

_SEGMENT = re.compile(r"\.([A-Za-z_][\w-]*)|\[(-?\d+)\]")


def compile_jsonpath(expression: str) -> Path:
    if not expression.startswith("$"):
        raise ValueError(f"jsonpath {expression!r} must start with `$`")
    segments: list[str | int] = []
    pos = 1
    while pos < len(expression):
        match = _SEGMENT.match(expression, pos)
        if match is None:
            raise ValueError(
                f"unsupported jsonpath {expression!r} at position {pos}: "
                "only `.name` and `[index]` segments are supported"
            )
        segments.append(match[1] if match[1] is not None else int(match[2]))
        pos = match.end()
    return tuple(segments)


def evaluate_jsonpath(path: Path, document: Any) -> Any:
    """Return the value at `path`. Raises LookupError if any segment is missing."""
    value = document
    for segment in path:
        if isinstance(segment, str):
            if not isinstance(value, dict) or segment not in value:
                raise LookupError(f"no key {segment!r}")
            value = value[segment]
        else:
            if not isinstance(value, list) or not -len(value) <= segment < len(value):
                raise LookupError(f"no index [{segment}]")
            value = value[segment]
    return value
