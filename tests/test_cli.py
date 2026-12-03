from __future__ import annotations

from pathlib import Path

import pytest

from perfsurge import __version__
from perfsurge.cli import main

SCENARIO = Path(__file__).resolve().parent.parent / "examples" / "scenarios" / "checkout.yaml"


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_validate_ok(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    assert main(["validate", str(SCENARIO)]) == 0
    assert "OK: checkout-journey (2 steps, ramping-arrival-rate)" in capsys.readouterr().out


def test_validate_reports_file_line_and_path(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text(SCENARIO.read_text().replace("path: /carts", "path: carts"))
    assert main(["validate", str(bad)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert f"{bad}:20: steps[1].request.path: path must start with `/`" in captured.err


def test_validate_missing_file(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    assert main(["validate", str(tmp_path / "nope.yaml")]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_no_command_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "validate" in capsys.readouterr().out


@pytest.mark.parametrize("payload", [b"\xff\xfe\x00bad", "name: ok\n".encode("utf-16")])
def test_validate_non_utf8_is_exit_2_not_a_traceback(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, payload: bytes
) -> None:
    f = tmp_path / "bin.yaml"
    f.write_bytes(payload)
    assert main(["validate", str(f)]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_validate_directory_is_exit_2(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    assert main(["validate", str(tmp_path)]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_validate_cyclic_yaml_is_exit_1_not_a_traceback(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    bad = tmp_path / "cycle.yaml"
    bad.write_text(SCENARIO.read_text().replace("path: /carts,", "path: /carts, json: &a [*a],"))
    assert main(["validate", str(bad)]) == 1
    assert "nested too deeply" in capsys.readouterr().err


def test_validate_duplicate_key_is_exit_1_with_line(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    bad = tmp_path / "dup.yaml"
    bad.write_text(SCENARIO.read_text() + "name: again\n")
    assert main(["validate", str(bad)]) == 1
    assert f"{bad}:{len(bad.read_text().splitlines())}" in capsys.readouterr().err
