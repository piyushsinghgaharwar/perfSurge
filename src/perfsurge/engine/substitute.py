"""`${name}` substitution into request paths, headers and JSON bodies.

Rules (ADR-0009):
* A JSON string that is *exactly* `"${name}"` becomes the variable's value with its type intact,
  so an extracted integer id stays an integer in the body.
* Anywhere else the value is embedded as text: strings as-is, everything else as JSON
  (`5`, `true`, `null`, `{"a": 1}`).
* In paths, embedded values are percent-encoded, so a value containing `/`, `?` or a space
  cannot change the shape of the URL.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

_REF = re.compile(r"\$\{([^}]*)\}")


def _as_text(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value)


def substitute_text(text: str, variables: Mapping[str, Any]) -> str:
    return _REF.sub(lambda m: _as_text(variables[m[1]]), text)


def substitute_path(path: str, variables: Mapping[str, Any]) -> str:
    return _REF.sub(lambda m: quote(_as_text(variables[m[1]]), safe=""), path)


def substitute_json(value: Any, variables: Mapping[str, Any]) -> Any:
    if isinstance(value, str):
        whole = _REF.fullmatch(value)
        return variables[whole[1]] if whole else substitute_text(value, variables)
    if isinstance(value, dict):
        return {
            substitute_text(k, variables) if isinstance(k, str) else k: substitute_json(
                v, variables
            )
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [substitute_json(v, variables) for v in value]
    return value
