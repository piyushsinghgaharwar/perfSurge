from __future__ import annotations

from typing import Any

import pytest

from perfsurge.engine.substitute import substitute_json, substitute_path, substitute_text

VARS: dict[str, Any] = {
    "s": "abc",
    "n": 5,
    "b": True,
    "none": None,
    "obj": {"a": 1},
    "odd": "a/b c?d",
}


def test_text_embeds_strings_as_is_and_other_values_as_json() -> None:
    assert substitute_text("Bearer ${s}", VARS) == "Bearer abc"
    assert substitute_text("${n}-${b}-${none}", VARS) == "5-true-null"
    assert substitute_text("x=${obj}", VARS) == 'x={"a": 1}'
    assert substitute_text("no refs, $s {s} $", VARS) == "no refs, $s {s} $"


def test_path_values_are_percent_encoded() -> None:
    assert substitute_path("/carts/${s}/items", VARS) == "/carts/abc/items"
    assert substitute_path("/x/${odd}", VARS) == "/x/a%2Fb%20c%3Fd"
    assert substitute_path("/p?q=${odd}&n=${n}", VARS) == "/p?q=a%2Fb%20c%3Fd&n=5"
    # The template's own characters are left alone; only substituted values are encoded.
    assert substitute_path("/a b/${s}", VARS) == "/a b/abc"


def test_json_whole_string_reference_keeps_the_type() -> None:
    body = {"id": "${n}", "ok": "${b}", "gone": "${none}", "o": "${obj}", "s": "${s}"}
    assert substitute_json(body, VARS) == {
        "id": 5,
        "ok": True,
        "gone": None,
        "o": {"a": 1},
        "s": "abc",
    }


def test_json_embedded_reference_becomes_text() -> None:
    assert substitute_json({"label": "item-${n}"}, VARS) == {"label": "item-5"}
    # A reference at the start of a longer string is embedded too, not "whole".
    assert substitute_json(["${n}-suffix", "${n}${n}"], VARS) == ["5-suffix", "55"]


def test_json_recurses_through_lists_dicts_and_keys() -> None:
    body = {"k-${s}": [1, {"deep": ["${n}", "x${s}"]}], "plain": 3.5, "flag": False}
    assert substitute_json(body, VARS) == {
        "k-abc": [1, {"deep": [5, "xabc"]}],
        "plain": 3.5,
        "flag": False,
    }


def test_non_string_keys_and_scalars_pass_through() -> None:
    assert substitute_json({1: "${n}"}, VARS) == {1: 5}
    assert substitute_json(None, VARS) is None
    assert substitute_json(7, VARS) == 7


def test_input_is_not_mutated() -> None:
    body = {"a": ["${n}"]}
    substitute_json(body, VARS)
    assert body == {"a": ["${n}"]}


def test_undefined_variable_is_a_key_error() -> None:
    # Validation rules this out for scenarios; reaching it would be a bug, so fail loudly.
    with pytest.raises(KeyError):
        substitute_text("${missing}", VARS)
