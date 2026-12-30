from __future__ import annotations

from typing import Any

import pytest

from perfsurge.scenario.jsonpath import compile_jsonpath, evaluate_jsonpath

DOC: dict[str, Any] = {
    "access_token": "t0k",
    "items": [{"sku": "a"}, {"sku": "b"}, {"sku": "c"}],
    "nested": {"x-y": {"z": 0}},
    "flag": False,
    "none": None,
}


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        ("$", DOC),
        ("$.access_token", "t0k"),
        ("$.items[0].sku", "a"),
        ("$.items[2].sku", "c"),
        ("$.items[-1].sku", "c"),
        ("$.items[-3].sku", "a"),
        ("$.nested.x-y.z", 0),
        ("$.flag", False),  # falsy values are values, not "missing"
        ("$.none", None),
    ],
)
def test_evaluate(expr: str, expected: Any) -> None:
    assert evaluate_jsonpath(compile_jsonpath(expr), DOC) == expected


def test_root_array() -> None:
    assert evaluate_jsonpath(compile_jsonpath("$[0].id"), [{"id": 7}]) == 7


def test_compile_returns_segments() -> None:
    assert compile_jsonpath("$.a[3].b[-1]") == ("a", 3, "b", -1)


@pytest.mark.parametrize(
    ("expr", "fragment"),
    [
        ("access_token", "must start with `$`"),
        ("", "must start with `$`"),
        ("$..id", "position 1"),
        ("$.items[*]", "position 7"),
        ("$.items[?(@.x)]", "unsupported"),
        ("$['quoted']", "unsupported"),
        ("$.", "unsupported"),
        ("$.1abc", "unsupported"),
        ("$.a b", "unsupported"),
        ("$[1", "unsupported"),
        ("$x", "unsupported"),
    ],
)
def test_rejects_unsupported(expr: str, fragment: str) -> None:
    with pytest.raises(ValueError, match=fragment.replace("$", r"\$").replace("[", r"\[")):
        compile_jsonpath(expr)


@pytest.mark.parametrize(
    ("expr", "doc", "fragment"),
    [
        ("$.missing", DOC, "no key 'missing'"),
        ("$.items[3]", DOC, r"no index \[3\]"),
        ("$.items[-4]", DOC, r"no index \[-4\]"),
        ("$.access_token.x", DOC, "no key 'x'"),  # key on a string
        ("$.access_token.t0", DOC, "no key 't0'"),  # ...even if the string contains the key
        ("$.items.sku", DOC, "no key 'sku'"),  # key on a list
        ("$[0]", {"0": 1}, r"no index \[0\]"),  # index on a dict
        ("$.flag[0]", DOC, r"no index \[0\]"),  # index on a bool (bool is an int subclass)
    ],
)
def test_missing_raises_lookup_error(expr: str, doc: Any, fragment: str) -> None:
    with pytest.raises(LookupError, match=fragment):
        evaluate_jsonpath(compile_jsonpath(expr), doc)
