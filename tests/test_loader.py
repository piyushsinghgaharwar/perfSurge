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
