"""Functional tests for the Swift ban checker.

The checker is a CLI, so every test invokes it as a subprocess against a
throwaway tree and asserts on exit code plus the reported file:line list.
"""

import pathlib
import subprocess
import sys

CHECKER = pathlib.Path(__file__).resolve().parent / "check_swift_bans.py"


def _run(root: pathlib.Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECKER), str(root)],
        capture_output=True,
        text=True,
        check=False,
    )


def _write(root: pathlib.Path, relative: str, source: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")


def test_tree_without_swift_files_passes(tmp_path: pathlib.Path) -> None:
    _write(tmp_path, "app.py", "print('not swift')\n")

    result = _run(tmp_path)

    assert result.returncode == 0
    assert result.stdout == ""


def test_print_call_is_rejected(tmp_path: pathlib.Path) -> None:
    _write(tmp_path, "App/Feature.swift", 'func go() {\n    print("hi")\n}\n')

    result = _run(tmp_path)

    assert result.returncode == 1
    assert "App/Feature.swift:2" in result.stdout
    assert "print(" in result.stdout


def test_legacy_observation_is_rejected(tmp_path: pathlib.Path) -> None:
    _write(
        tmp_path,
        "App/Model.swift",
        'final class Model: ObservableObject {\n    @Published var name = ""\n}\n',
    )

    result = _run(tmp_path)

    assert result.returncode == 1
    assert "App/Model.swift:1" in result.stdout
    assert "App/Model.swift:2" in result.stdout


def test_dispatch_queue_and_unchecked_sendable_are_rejected(tmp_path: pathlib.Path) -> None:
    _write(
        tmp_path,
        "App/Worker.swift",
        "final class Worker: @unchecked Sendable {}\nfunc run() { DispatchQueue.main.async {} }\n",
    )

    result = _run(tmp_path)

    assert result.returncode == 1
    assert "App/Worker.swift:1" in result.stdout
    assert "App/Worker.swift:2" in result.stdout


def test_navigation_view_is_rejected(tmp_path: pathlib.Path) -> None:
    _write(tmp_path, "App/Root.swift", 'var body: some View { NavigationView { Text("x") } }\n')

    result = _run(tmp_path)

    assert result.returncode == 1
    assert "App/Root.swift:1" in result.stdout


def test_xctest_assert_in_unit_tests_is_rejected_but_ui_tests_are_allowed(
    tmp_path: pathlib.Path,
) -> None:
    _write(tmp_path, "Tests/CoreTests/MoodTests.swift", "XCTAssertEqual(1, 1)\n")
    _write(tmp_path, "AppUITests/LaunchTests.swift", "XCTAssertTrue(app.exists)\n")

    result = _run(tmp_path)

    assert result.returncode == 1
    assert "Tests/CoreTests/MoodTests.swift:1" in result.stdout
    assert "LaunchTests.swift" not in result.stdout


def test_banned_words_in_comments_and_strings_are_ignored(tmp_path: pathlib.Path) -> None:
    _write(
        tmp_path,
        "App/Notes.swift",
        '// print("debug") is banned, use Logger\n'
        'let hint = "Use NavigationStack, not NavigationView"\n'
        "/* DispatchQueue is banned */\n",
    )

    result = _run(tmp_path)

    assert result.returncode == 0


def test_build_and_package_folders_are_skipped(tmp_path: pathlib.Path) -> None:
    _write(tmp_path, ".build/checkouts/Dep/Dep.swift", 'print("vendored")\n')
    _write(tmp_path, "DerivedData/Gen.swift", 'print("generated")\n')

    result = _run(tmp_path)

    assert result.returncode == 0


def test_logger_and_observable_pass(tmp_path: pathlib.Path) -> None:
    _write(
        tmp_path,
        "App/Model.swift",
        "import Observation\nimport OSLog\n\n"
        "@Observable final class Model {\n"
        '    private let log = Logger(subsystem: "app", category: "model")\n'
        '    func greet() { log.info("hi") }\n'
        "}\n",
    )

    result = _run(tmp_path)

    assert result.returncode == 0
