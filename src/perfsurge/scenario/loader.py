"""Load a scenario from YAML text, reporting problems as `path` + line number + message."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from perfsurge.scenario.model import Scenario


@dataclass(frozen=True)
class Problem:
    path: str  # e.g. "workload.stages[0].duration"; "" for the document root
    line: int | None  # 1-based; None if it cannot be located
    message: str


class ScenarioError(Exception):
    def __init__(self, problems: list[Problem]) -> None:
        self.problems = problems
        super().__init__(f"{len(problems)} problem(s) in scenario")


def _format_path(loc: tuple[int | str, ...]) -> str:
    out = ""
    for part in loc:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out


def _line_of(root: yaml.Node | None, loc: tuple[int | str, ...]) -> int | None:
    """Line of the deepest node along `loc` that exists (the error may name a missing key)."""
    node = root
    if node is None:
        return None
    for part in loc:
        child: yaml.Node | None = None
        if isinstance(node, yaml.MappingNode):
            for key_node, value_node in node.value:
                if getattr(key_node, "value", None) == part:
                    child = value_node
                    break
        elif (
            isinstance(node, yaml.SequenceNode) and isinstance(part, int) and part < len(node.value)
        ):
            child = node.value[part]
        if child is None:
            break
        node = child
    return node.start_mark.line + 1


class _StrictLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate mapping keys instead of silently keeping the last."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
        seen: set[Any] = set()
        for key_node, _ in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":  # `<<: *base` may be overridden
                continue
            key = self.construct_object(key_node, deep=True)
            if key in seen:
                raise yaml.constructor.ConstructorError(
                    None, None, f"duplicate key {key!r}", key_node.start_mark
                )
            seen.add(key)
        return super().construct_mapping(node, deep)


def load_scenario(text: str) -> Scenario:
    """Parse and validate. Raises ScenarioError carrying the problems found (see ADR-0006)."""
    try:
        root = yaml.compose(text)
        data: Any = yaml.load(text, Loader=_StrictLoader)
    except RecursionError:
        raise ScenarioError([Problem("", None, "document is nested too deeply")]) from None
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        problem = getattr(exc, "problem", None) or "invalid YAML"
        raise ScenarioError([Problem("", mark.line + 1 if mark else None, problem)]) from exc
    if not isinstance(data, dict):
        raise ScenarioError([Problem("", 1, "a scenario must be a YAML mapping")])
    try:
        return Scenario.model_validate(data)
    except ValidationError as exc:
        problems = [
            Problem(
                path=_format_path(err["loc"]),
                line=_line_of(root, err["loc"]),
                message=err["msg"].removeprefix("Value error, "),
            )
            for err in exc.errors()
        ]
        raise ScenarioError(problems) from exc


def load_scenario_file(path: Path) -> Scenario:
    return load_scenario(path.read_text(encoding="utf-8"))
