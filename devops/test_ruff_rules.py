"""Functional tests for the rules the repo's ruff config enforces.

Ruff runs as a subprocess with the repo pyproject.toml against a throwaway
file, so each test asserts what a commit would actually be told.
"""

import pathlib
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]


def _ruff(target: pathlib.Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--no-cache",
            "--config",
            str(REPO / "pyproject.toml"),
            "--output-format",
            "concise",
            str(target),
        ],
        capture_output=True,
        text=True,
        check=False,
    )


def _check(tmp_path: pathlib.Path, source: str) -> subprocess.CompletedProcess[str]:
    target = tmp_path / "sample.py"
    target.write_text(source, encoding="utf-8")
    return _ruff(target)


def _assert_rejected(result: subprocess.CompletedProcess[str], code: str, line: int) -> None:
    assert result.returncode == 1, result.stdout + result.stderr
    assert any(
        f"sample.py:{line}:" in row and f" {code} " in row for row in result.stdout.splitlines()
    ), result.stdout


def _function_with_arguments(count: int) -> str:
    names = [f"a{index}" for index in range(count)]
    signature = ", ".join(f"{name}: int" for name in names)
    return f"def total({signature}) -> int:\n    return {' + '.join(names)}\n"


def _function_with_statements(count: int) -> str:
    # ruff does not count the closing return as a statement.
    body = "    value += 1\n" * count
    return f"def bump(value: int) -> int:\n{body}    return value\n"


@pytest.mark.parametrize(
    ("source", "line"),
    [
        pytest.param("from __future__ import annotations\n", 1, id="future-annotations"),
        pytest.param(
            "import typing\n\nif typing.TYPE_CHECKING:\n    pass\n", 3, id="type-checking"
        ),
        pytest.param(
            "import typing as tp\n\nif tp.TYPE_CHECKING:\n    pass\n",
            3,
            id="aliased-type-checking",
        ),
        pytest.param(
            "import typing_extensions as te\n\nif te.TYPE_CHECKING:\n    pass\n",
            3,
            id="typing-extensions",
        ),
        pytest.param('import sys\n\nsys.path.insert(0, "x")\n', 3, id="path-insert"),
        pytest.param('import sys\n\nsys.path.append("x")\n', 3, id="path-append"),
        pytest.param('import sys\n\nsys.path.extend(["x"])\n', 3, id="path-extend"),
        pytest.param('import sys as s\n\ns.path.append("x")\n', 3, id="aliased-sys"),
        pytest.param('from sys import path as p\n\np.append("x")\n', 1, id="path-member-import"),
    ],
)
def test_banned_api_is_rejected(tmp_path: pathlib.Path, source: str, line: int) -> None:
    _assert_rejected(_check(tmp_path, source), "TID251", line)


def test_eight_arguments_are_rejected(tmp_path: pathlib.Path) -> None:
    _assert_rejected(_check(tmp_path, _function_with_arguments(8)), "PLR0913", 1)


def test_seven_arguments_are_accepted(tmp_path: pathlib.Path) -> None:
    result = _check(tmp_path, _function_with_arguments(7))

    assert result.returncode == 0, result.stdout


def test_fifty_one_statements_are_rejected(tmp_path: pathlib.Path) -> None:
    _assert_rejected(_check(tmp_path, _function_with_statements(51)), "PLR0915", 1)


def test_fifty_statements_are_accepted(tmp_path: pathlib.Path) -> None:
    result = _check(tmp_path, _function_with_statements(50))

    assert result.returncode == 0, result.stdout


def test_unannotated_public_function_is_rejected(tmp_path: pathlib.Path) -> None:
    result = _check(tmp_path, "def double(value):\n    return value * 2\n")

    _assert_rejected(result, "ANN001", 1)
    _assert_rejected(result, "ANN201", 1)


def test_fastapi_dependency_without_annotated_is_rejected(tmp_path: pathlib.Path) -> None:
    source = (
        "import fastapi\n\n"
        "router = fastapi.APIRouter()\n\n\n"
        "def number() -> int:\n    return 1\n\n\n"
        '@router.get("/")\n'
        "def read(value: int = fastapi.Depends(number)) -> int:\n    return value\n"
    )

    _assert_rejected(_check(tmp_path, source), "FAST002", 11)


def test_sphinx_config_may_extend_the_import_path() -> None:
    result = _ruff(REPO / "docs" / "conf.py")

    assert result.returncode == 0, result.stdout
