from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

from perfsurge.scenario import ScenarioError, load_scenario, load_scenario_file

ROOT = Path(__file__).resolve().parent.parent

GOOD: dict[str, Any] = {
    "name": "t",
    "target": "http://localhost:8000",
    "variables": {"user": "alice"},
    "workload": {"template": "load", "stages": [{"duration": "1m", "target": 10}]},
    "thresholds": {"http_req_duration": ["p(95) < 300ms"]},
    "steps": [
        {
            "name": "login",
            "request": {"method": "POST", "path": "/login", "json": {"u": "${user}"}},
            "extract": {"token": {"from": "body", "jsonpath": "$.t"}},
        },
        {"name": "me", "request": {"path": "/me", "headers": {"Authorization": "Bearer ${token}"}}},
    ],
}


def make(**overrides: Any) -> dict[str, Any]:
    data = copy.deepcopy(GOOD)
    for key, value in overrides.items():
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
    return data


def errors_of(data: dict[str, Any]) -> list[tuple[str, str]]:
    import yaml

    with pytest.raises(ScenarioError) as exc:
        load_scenario(yaml.safe_dump(data))
    return [(p.path, p.message) for p in exc.value.problems]


def test_good_scenario_loads() -> None:
    import yaml

    s = load_scenario(yaml.safe_dump(GOOD))
    assert s.workload.resolved_executor == "ramping-arrival-rate"
    assert s.workload.stages[0].duration_ms == 60_000
    assert len(s.parsed_thresholds()) == 1


def test_shipped_example_is_valid() -> None:
    s = load_scenario_file(ROOT / "examples" / "scenarios" / "checkout.yaml")
    assert s.name == "checkout-journey"


def test_unknown_key_is_rejected_so_typos_cannot_disable_checks() -> None:
    data = make()
    data["thresold"] = {}
    assert any(path == "thresold" for path, _ in errors_of(data))


def test_template_supplies_executor_but_explicit_executor_wins() -> None:
    import yaml

    data = make(workload={"template": "smoke", "vus": 1, "iterations": 5})
    assert load_scenario(yaml.safe_dump(data)).workload.resolved_executor == "per-vu-iterations"
    data = make(
        workload={
            "template": "smoke",
            "executor": "constant-vus",
            "vus": 2,
            "duration": "10s",
        }
    )
    assert load_scenario(yaml.safe_dump(data)).workload.resolved_executor == "constant-vus"


@pytest.mark.parametrize(
    ("workload", "fragment"),
    [
        ({}, "set `executor` or `template`"),
        ({"template": "load"}, "requires `stages`"),
        ({"executor": "constant-vus", "vus": 1}, "requires `duration`"),
        ({"executor": "constant-vus", "duration": "1m"}, "requires `vus`"),
        ({"executor": "constant-arrival-rate", "duration": "1m"}, "requires `rate`"),
        ({"executor": "per-vu-iterations", "vus": 1}, "requires `iterations`"),
        (
            {"executor": "constant-vus", "vus": 1, "duration": "1m", "rate": 5},
            "`rate` does not apply",
        ),
        (
            {"template": "load", "stages": [{"duration": "1m", "target": 1}], "vus": 3},
            "`vus` does not apply",
        ),
        ({"template": "load", "stages": [{"duration": "0s", "target": 1}]}, "positive"),
        (
            {"template": "load", "stages": [{"duration": "1m", "target": -1}]},
            "greater than or equal",
        ),
        ({"template": "bogus"}, "Input should be"),
    ],
)
def test_workload_rules(workload: dict[str, Any], fragment: str) -> None:
    messages = " | ".join(m for _, m in errors_of(make(workload=workload)))
    assert fragment in messages


@pytest.mark.parametrize(
    "target",
    [
        "localhost:8000",
        "ftp://x",
        "http://",
        "",
        "http://a b",
        "http://:80",
        "http://host:notaport",
        "http://host/?x=1",
        "http://host?x=1",
        "http://host/api?x=1",
        "http://host#frag",
        "http://host/#frag",
        "http://localhost:8000/",
        "http://host/api/",
    ],
)
def test_bad_target(target: str) -> None:
    assert errors_of(make(target=target))[0][0] == "target"


@pytest.mark.parametrize(
    "target", ["http://localhost:8000", "https://api.example.com", "http://10.0.0.1:9000/api/v1"]
)
def test_good_target(target: str) -> None:
    import yaml

    assert load_scenario(yaml.safe_dump(make(target=target))).target == target


def test_steps_required_and_nonempty() -> None:
    assert errors_of(make(steps=[]))[0][0] == "steps"
    assert errors_of(make(steps=None))[0][0] == "steps"


def test_path_must_be_absolute() -> None:
    data = make(steps=[{"name": "a", "request": {"path": "x"}}])
    assert errors_of(data) == [
        ("steps[0].request.path", "path must start with `/` (it is joined to `target`)")
    ]


def test_duplicate_step_names() -> None:
    step = {"name": "a", "request": {"path": "/"}}
    ((_, msg),) = errors_of(make(steps=[step, step]))
    assert "duplicate step name" in msg


def test_undefined_variable_in_path_header_and_nested_json() -> None:
    for request in (
        {"path": "/x/${nope}"},
        {"path": "/x", "headers": {"H": "${nope}"}},
        {"path": "/x", "json": {"a": [{"b": "v-${nope}"}]}},
    ):
        ((_, msg),) = errors_of(make(steps=[{"name": "a", "request": request}]))
        assert "`${nope}` is not defined" in msg


def test_undefined_variable_in_json_keys_and_header_names() -> None:
    for request in (
        {"path": "/x", "json": {"${nope}": 1}},
        {"path": "/x", "json": [{"k-${nope}": 1}]},
        {"path": "/x", "headers": {"X-${nope}": "a"}},
    ):
        ((_, msg),) = errors_of(make(steps=[{"name": "a", "request": request}]))
        assert "`${nope}` is not defined" in msg


def test_extracted_variable_only_visible_to_later_steps() -> None:
    # Using a variable in the very step that extracts it is an error...
    same = {
        "name": "a",
        "request": {"path": "/${t}"},
        "extract": {"t": {"from": "body", "jsonpath": "$.t"}},
    }
    assert "`${t}` is not defined" in errors_of(make(steps=[same]))[0][1]
    # ...and so is using one before the step that extracts it.
    early = {"name": "b", "request": {"path": "/${t}"}}
    assert errors_of(make(steps=[early, same]))


def test_all_problems_reported_not_just_first() -> None:
    data = make(target="nope", thresholds={"bad": ["p(95) < 1ms"]})
    assert {path for path, _ in errors_of(data)} >= {"target", "thresholds"}


@pytest.mark.parametrize(
    ("extractor", "fragment"),
    [
        ({"from": "body"}, "requires `jsonpath`"),
        ({"from": "body", "jsonpath": "access_token"}, "must start with `$`"),
        ({"from": "body", "jsonpath": "$..id"}, "unsupported jsonpath"),
        ({"from": "body", "jsonpath": "$.items[*]"}, "unsupported jsonpath"),
        ({"from": "body", "jsonpath": "$.a", "name": "x"}, "`name` does not apply"),
        ({"from": "header"}, "requires `name`"),
        ({"from": "cookie", "jsonpath": "$.a", "name": "s"}, "`jsonpath` does not apply"),
        ({"from": "nowhere", "name": "x"}, "Input should be"),
    ],
)
def test_extractor_rules(extractor: dict[str, Any], fragment: str) -> None:
    step = {"name": "a", "request": {"path": "/"}, "extract": {"v": extractor}}
    messages = " | ".join(m for _, m in errors_of(make(steps=[step])))
    assert fragment in messages


def test_bad_variable_names() -> None:
    assert errors_of(make(variables={"1bad": "x"}))
    step = {
        "name": "a",
        "request": {"path": "/"},
        "extract": {"bad-name": {"from": "header", "name": "X"}},
    }
    assert errors_of(make(steps=[step]))


def test_threshold_errors_surface_with_message() -> None:
    ((path, msg),) = errors_of(make(thresholds={"http_req_duration": ["p(95) = 3"]}))
    assert path == "thresholds" and "invalid threshold" in msg
    assert errors_of(make(thresholds={"http_req_duration": []}))


def test_models_are_immutable() -> None:
    import yaml

    s = load_scenario(yaml.safe_dump(GOOD))
    with pytest.raises(Exception, match="frozen"):
        s.name = "other"  # type: ignore[misc]


# --- `${var}` where nothing could ever resolve it ---------------------------------------------


def test_references_in_target_variables_and_extractor_names_are_rejected() -> None:
    assert any(
        "not supported in target" in m for _, m in errors_of(make(target="http://${host}:8000"))
    )
    assert any(
        "not supported in variable values" in m
        for _, m in errors_of(make(variables={"a": "${undefined}"}))
    )
    step = {
        "name": "a",
        "request": {"path": "/"},
        "extract": {"v": {"from": "header", "name": "X-${typo}"}},
    }
    assert any("not supported in extractor names" in m for _, m in errors_of(make(steps=[step])))


def test_non_string_variable_values_are_still_fine() -> None:
    import yaml

    data = make(
        variables={"user": "a", "n": 5, "f": 1.5, "b": True, "s": "plain $text {not a ref}"}
    )
    assert load_scenario(yaml.safe_dump(data)).variables["n"] == 5
