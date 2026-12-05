from __future__ import annotations

import pytest

from perfsurge.scenario import ScenarioError, load_scenario

VALID = """\
name: t
target: http://localhost:8000
workload:
  template: load
  stages:
    - { duration: 1m, target: 5 }
steps:
  - name: a
    request: { path: /x }
"""


def problems(text: str) -> list[tuple[str, int | None, str]]:
    with pytest.raises(ScenarioError) as exc:
        load_scenario(text)
    return [(p.path, p.line, p.message) for p in exc.value.problems]


def test_valid() -> None:
    assert load_scenario(VALID).name == "t"


def test_error_points_at_the_offending_line() -> None:
    text = VALID.replace("duration: 1m", "duration: 1x")
    ((path, line, msg),) = problems(text)
    assert path == "workload.stages[0].duration"
    assert line == 6
    assert "invalid duration" in msg
    assert "Value error" not in msg


def test_missing_key_reports_parent_line() -> None:
    text = VALID.replace("target: http://localhost:8000\n", "")
    ((path, line, _),) = problems(text)
    assert (path, line) == ("target", 1)


def test_second_step_index_in_path_and_line() -> None:
    text = VALID + "  - name: b\n    request: { path: bad }\n"
    ((path, line, _),) = problems(text)
    assert path == "steps[1].request.path"
    assert line == 11


def test_yaml_syntax_error_has_line() -> None:
    ((path, line, _),) = problems("name: [unclosed\ntarget: x\n")
    assert path == "" and line is not None


@pytest.mark.parametrize("text", ["", "- a\n- b\n", "just a string", "42"])
def test_root_must_be_mapping(text: str) -> None:
    ((path, _, msg),) = problems(text)
    assert path == "" and "mapping" in msg


# --- duplicate keys: the last one used to win silently, disabling the first ----------------


def test_duplicate_top_level_key_is_rejected_at_the_second_occurrence() -> None:
    text = VALID + "thresholds:\n  http_req_failed: ['rate < 0.01']\n"
    text += "thresholds:\n  http_req_failed: ['rate < 0.5']\n"
    ((_, line, msg),) = problems(text)
    assert "duplicate key 'thresholds'" in msg
    assert line == len(text.splitlines()) - 1  # the second `thresholds:` line


def test_duplicate_nested_key_is_rejected() -> None:
    text = VALID.replace("template: load", "template: load\n  template: smoke")
    ((_, line, msg),) = problems(text)
    assert "duplicate key 'template'" in msg and line == 5


def test_duplicate_key_in_flow_mapping_is_rejected() -> None:
    text = VALID.replace("{ path: /x }", "{ path: /x, path: /y }")
    ((_, _, msg),) = problems(text)
    assert "duplicate key 'path'" in msg


def test_same_key_in_different_mappings_is_fine() -> None:
    text = VALID + "  - name: b\n    request: { path: /y }\n"  # `name`/`request` repeat per step
    assert len(load_scenario(text).steps) == 2


def test_yaml_merge_keys_may_be_overridden() -> None:
    text = VALID.replace(
        "steps:\n",
        "base: &base { method: GET, path: /base }\nsteps:\n",
    ).replace("request: { path: /x }", "request: { <<: *base, path: /x }")
    # `base` is not a scenario key, so this is rejected, but for that reason and not as a duplicate.
    ((path, _, msg),) = problems(text)
    assert path == "base" and "duplicate" not in msg


def test_anchor_reuse_for_shared_headers_still_works() -> None:
    text = VALID.replace(
        "    request: { path: /x }\n",
        "    request: { path: /x, headers: &h { A: '1' } }\n"
        "  - name: b\n    request: { path: /y, headers: *h }\n",
    )
    assert load_scenario(text).steps[1].request.headers == {"A": "1"}


# --- recursion: cyclic anchors and absurd nesting used to crash with a traceback -----------


def body(json_literal: str) -> str:
    return VALID.replace("request: { path: /x }", f"request: {{ path: /x, json: {json_literal} }}")


@pytest.mark.parametrize("literal", ["&a [*a]", "&a { k: *a }", "[" * 150 + "]" * 150])
def test_cyclic_or_too_deep_body_is_a_problem_not_a_crash(literal: str) -> None:
    ((_, _, msg),) = problems(body(literal))
    assert "nested too deeply" in msg


def test_nesting_within_the_limit_is_accepted() -> None:
    assert load_scenario(body("[" * 50 + "]" * 50)).steps[0].request.json_body is not None


def test_pathologically_deep_document_is_a_problem_not_a_crash() -> None:
    ((_, _, msg),) = problems(body("[" * 20000 + "]" * 20000))
    assert "nested too deeply" in msg


@pytest.mark.parametrize(
    "mutate",
    [
        lambda t: t + "foo: &a [*a]\n",  # unknown key
        lambda t: t.replace("template: load", "template: &a [*a]"),  # known field, wrong type
        lambda t: t + "foo: " + "[" * 400 + "]" * 400 + "\n",
    ],
)
def test_cyclic_or_deep_values_outside_the_body_are_ordinary_problems(
    mutate: object,
) -> None:
    assert problems(mutate(VALID))  # type: ignore[operator]  # a ScenarioError, not a crash
