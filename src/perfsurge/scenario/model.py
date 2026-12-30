"""The scenario model: the one contract shared by CLI, engine, UI and Python DSL (ADR-0004)."""

from __future__ import annotations

import re
from typing import Annotated, Any, Literal, Self
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from perfsurge.scenario.duration import parse_duration_ms
from perfsurge.scenario.jsonpath import compile_jsonpath
from perfsurge.scenario.threshold import Threshold, parse_threshold

Executor = Literal[
    "constant-vus",
    "ramping-vus",
    "constant-arrival-rate",
    "ramping-arrival-rate",
    "per-vu-iterations",
]
Template = Literal["smoke", "load", "stress", "spike", "soak", "breakpoint"]

# A template names the *intent* of a test and supplies the executor when none is given.
# Rate-based (open model) is the default for everything except smoke, per ADR-0003.
TEMPLATE_EXECUTORS: dict[str, Executor] = {
    "smoke": "per-vu-iterations",
    "load": "ramping-arrival-rate",
    "stress": "ramping-arrival-rate",
    "spike": "ramping-arrival-rate",
    "soak": "ramping-arrival-rate",
    "breakpoint": "ramping-arrival-rate",
}

_VAR_REF = re.compile(r"\$\{([^}]*)\}")
_VAR_NAME = re.compile(r"[A-Za-z_]\w*")


class _Model(BaseModel):
    # Unknown keys are errors: a typo like `thresold:` must not silently disable a check.
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


class Stage(_Model):
    duration: str
    target: Annotated[int, Field(ge=0)]

    @field_validator("duration")
    @classmethod
    def _duration(cls, v: str) -> str:
        parse_duration_ms(v)
        return v

    @property
    def duration_ms(self) -> int:
        return parse_duration_ms(self.duration)


class Workload(_Model):
    template: Template | None = None
    executor: Executor | None = None
    stages: list[Stage] = []
    vus: Annotated[int, Field(ge=1)] | None = None
    rate: Annotated[float, Field(gt=0)] | None = None
    duration: str | None = None
    iterations: Annotated[int, Field(ge=1)] | None = None

    @field_validator("duration")
    @classmethod
    def _duration(cls, v: str | None) -> str | None:
        if v is not None:
            parse_duration_ms(v)
        return v

    @model_validator(mode="after")
    def _resolve_and_check(self) -> Self:
        executor = self.executor
        if executor is None:
            if self.template is None:
                raise ValueError("set `executor` or `template` (a template implies an executor)")
            executor = TEMPLATE_EXECUTORS[self.template]
            object.__setattr__(self, "executor", executor)  # frozen model: resolve once, here

        required: dict[str, list[str]] = {
            "constant-vus": ["vus", "duration"],
            "ramping-vus": ["stages"],
            "constant-arrival-rate": ["rate", "duration"],
            "ramping-arrival-rate": ["stages"],
            "per-vu-iterations": ["vus", "iterations"],
        }
        allowed = set(required[executor])
        for name in required[executor]:
            if not getattr(self, name):
                raise ValueError(f"executor {executor!r} requires `{name}`")
        for name in ("stages", "vus", "rate", "duration", "iterations"):
            if name not in allowed and getattr(self, name):
                raise ValueError(f"`{name}` does not apply to executor {executor!r}")
        return self

    @property
    def resolved_executor(self) -> Executor:
        assert self.executor is not None  # guaranteed by validation
        return self.executor


class Extractor(_Model):
    source: Literal["body", "header", "cookie"] = Field(alias="from")
    jsonpath: str | None = None
    name: str | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        if v is not None:
            _reject_reference(v, "extractor names")
        return v

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.source == "body":
            if not self.jsonpath:
                raise ValueError("`from: body` requires `jsonpath`")
            compile_jsonpath(self.jsonpath)
            if self.name is not None:
                raise ValueError("`name` does not apply to `from: body`")
        else:
            if not self.name:
                raise ValueError(f"`from: {self.source}` requires `name`")
            if self.jsonpath is not None:
                raise ValueError(f"`jsonpath` does not apply to `from: {self.source}`")
        return self


class Request(_Model):
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"] = "GET"
    path: str
    headers: dict[str, str] = {}
    json_body: Any = Field(default=None, alias="json")

    @field_validator("path")
    @classmethod
    def _path(cls, v: str) -> str:
        if not v.startswith("/"):
            raise ValueError("path must start with `/` (it is joined to `target`)")
        return v


class Step(_Model):
    name: Annotated[str, Field(min_length=1)]
    request: Request
    extract: dict[str, Extractor] = {}

    @field_validator("extract")
    @classmethod
    def _names(cls, v: dict[str, Extractor]) -> dict[str, Extractor]:
        for key in v:
            if not _VAR_NAME.fullmatch(key):
                raise ValueError(f"invalid variable name {key!r}")
        return v


_MAX_BODY_DEPTH = 100


def _strings(value: Any, depth: int = 0) -> list[str]:
    """Every string inside a JSON-like value (so `${var}` is found in nested bodies).

    The depth limit also catches YAML anchors that refer to themselves (`&a [*a]`).
    """
    if depth > _MAX_BODY_DEPTH:
        raise ValueError("request body is nested too deeply (or contains a cycle)")
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for k, v in value.items() for s in (*_strings(k), *_strings(v, depth + 1))]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v, depth + 1)]
    return []


def _reject_reference(value: str, where: str) -> None:
    # `${var}` is only expanded in request paths, headers and bodies. Anywhere else it would be
    # sent or used literally, which is exactly the silent failure validation exists to prevent.
    if "${" in value:
        raise ValueError(f"`${{...}}` references are not supported in {where}")


class Scenario(_Model):
    name: Annotated[str, Field(min_length=1)]
    target: str
    variables: dict[str, str | int | float | bool] = {}
    workload: Workload
    thresholds: dict[str, list[str]] = {}
    steps: Annotated[list[Step], Field(min_length=1)]

    @field_validator("target")
    @classmethod
    def _target(cls, v: str) -> str:
        _reject_reference(v, "target")
        message = "target must be an http:// or https:// URL with a host"
        try:
            parts = urlsplit(v)
            _ = parts.port  # raises ValueError on a malformed port
        except ValueError:
            raise ValueError(message) from None
        if parts.scheme not in ("http", "https") or not parts.hostname or re.search(r"\s", v):
            raise ValueError(message)
        if parts.query or parts.fragment:
            raise ValueError("target must not contain a query or fragment")
        if parts.path.endswith("/"):
            raise ValueError("target must not end with `/` (step paths start with `/`)")
        return v

    @field_validator("variables")
    @classmethod
    def _variable_names(cls, v: dict[str, Any]) -> dict[str, Any]:
        for key, value in v.items():
            if not _VAR_NAME.fullmatch(key):
                raise ValueError(f"invalid variable name {key!r}")
            if isinstance(value, str):
                _reject_reference(value, f"variable values ({key!r})")
        return v

    @field_validator("thresholds")
    @classmethod
    def _thresholds(cls, v: dict[str, list[str]]) -> dict[str, list[str]]:
        for key, expressions in v.items():
            if not expressions:
                raise ValueError(f"{key!r} has no expressions")
            for expression in expressions:
                parse_threshold(key, expression)
        return v

    @model_validator(mode="after")
    def _steps_consistent(self) -> Self:
        known = set(self.variables)
        seen_names: set[str] = set()
        for index, step in enumerate(self.steps):
            where = f"steps[{index}] ({step.name!r})"
            if step.name in seen_names:
                raise ValueError(f"{where}: duplicate step name")
            seen_names.add(step.name)
            req = step.request
            text = [req.path, *req.headers, *req.headers.values(), *_strings(req.json_body)]
            for ref in (m[1] for s in text for m in _VAR_REF.finditer(s)):
                if ref not in known:
                    raise ValueError(
                        f"{where}: `${{{ref}}}` is not defined; define it under `variables` "
                        "or extract it in an earlier step"
                    )
            known |= set(step.extract)  # visible to later steps only
        return self

    def parsed_thresholds(self) -> list[Threshold]:
        return [parse_threshold(k, e) for k, exprs in self.thresholds.items() for e in exprs]
