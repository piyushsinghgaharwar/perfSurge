from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from perfsurge.scenario.duration import parse_duration_ms


@pytest.mark.parametrize(
    ("text", "ms"),
    [("1ms", 1), ("500ms", 500), ("30s", 30_000), ("2m", 120_000), ("1h", 3_600_000)],
)
def test_valid(text: str, ms: int) -> None:
    assert parse_duration_ms(text) == ms


@pytest.mark.parametrize(
    "text", ["", "0s", "0ms", "10", "s", "1.5m", "1m30s", "-5s", " 5s", "5s ", "5 s", "5d", "5S"]
)
def test_invalid(text: str) -> None:
    with pytest.raises(ValueError, match="duration"):
        parse_duration_ms(text)


@given(n=st.integers(1, 10**6), unit=st.sampled_from([("ms", 1), ("s", 1000), ("m", 60_000)]))
def test_roundtrip_property(n: int, unit: tuple[str, int]) -> None:
    assert parse_duration_ms(f"{n}{unit[0]}") == n * unit[1]
