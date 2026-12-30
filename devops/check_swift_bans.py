"""Ban Swift patterns that the Swift style guide replaces with a modern API.

Usage: check_swift_bans.py [ROOT]   (default: repository root)

Each banned pattern has one replacement (see instruction/reference/SWIFT_STYLE.md):

- print(                      -> Logger (OSLog)
- ObservableObject, @Published -> @Observable (Observation)
- DispatchQueue               -> async/await, actors, Task
- @unchecked Sendable          -> a real Sendable type or an actor
- NavigationView              -> NavigationStack
- XCTAssert* in unit tests     -> Swift Testing #expect / #require (UI tests keep XCTest)

Comments and string literals are ignored, so docs and messages may name a banned API.
A tree without Swift files passes, so the hook is safe in non-Swift projects.
"""

import pathlib
import re
import sys

DEFAULT_ROOT = pathlib.Path(__file__).resolve().parents[1]

EXCLUDE_DIRS = {".build", "DerivedData", ".git", "node_modules", ".swiftpm", "Pods"}

BANS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?<![\w.])print\("), "print( -> use Logger (OSLog)"),
    (re.compile(r"\bObservableObject\b"), "ObservableObject -> use @Observable"),
    (re.compile(r"@Published\b"), "@Published -> use @Observable"),
    (re.compile(r"\bDispatchQueue\b"), "DispatchQueue -> use async/await, actors, Task"),
    (
        re.compile(r"@unchecked\s+Sendable\b"),
        "@unchecked Sendable -> make the type Sendable or an actor",
    ),
    (re.compile(r"\bNavigationView\b"), "NavigationView -> use NavigationStack"),
]

XCTEST_ASSERT = re.compile(r"\bXCTAssert\w*\(|\bXCTUnwrap\(|\bXCTFail\(")


def _iter_swift_files(root: pathlib.Path) -> list[pathlib.Path]:
    return sorted(
        path
        for path in root.rglob("*.swift")
        if not any(part in EXCLUDE_DIRS for part in path.relative_to(root).parts)
    )


def _strip_comments_and_strings(source: str) -> list[str]:
    """Return the source lines with comments and string contents blanked out."""
    out: list[str] = []
    in_block = False
    in_multiline_string = False
    for line in source.splitlines():
        kept: list[str] = []
        i = 0
        in_string = False
        while i < len(line):
            two = line[i : i + 2]
            three = line[i : i + 3]
            if in_block:
                if two == "*/":
                    in_block = False
                    i += 2
                else:
                    i += 1
            elif in_multiline_string:
                if three == '"""':
                    in_multiline_string = False
                    i += 3
                else:
                    i += 1
            elif in_string:
                if line[i] == "\\":
                    i += 2
                elif line[i] == '"':
                    in_string = False
                    i += 1
                else:
                    i += 1
            elif three == '"""':
                in_multiline_string = True
                i += 3
            elif two == "//":
                break
            elif two == "/*":
                in_block = True
                i += 2
            elif line[i] == '"':
                in_string = True
                kept.append('""')
                i += 1
            else:
                kept.append(line[i])
                i += 1
        out.append("".join(kept))
    return out


def _is_ui_test(relative: pathlib.Path) -> bool:
    return any(part.endswith("UITests") for part in relative.parts)


def _is_unit_test(relative: pathlib.Path) -> bool:
    return any(part == "Tests" or part.endswith("Tests") for part in relative.parts)


def _find_violations(root: pathlib.Path, path: pathlib.Path) -> list[str]:
    relative = path.relative_to(root)
    lines = _strip_comments_and_strings(path.read_text(encoding="utf-8"))
    check_xctest = _is_unit_test(relative) and not _is_ui_test(relative)
    violations: list[str] = []
    for number, line in enumerate(lines, start=1):
        for pattern, message in BANS:
            if pattern.search(line):
                violations.append(f"{relative}:{number}  {message}")
        if check_xctest and XCTEST_ASSERT.search(line):
            violations.append(
                f"{relative}:{number}  XCTAssert in unit tests -> use Swift Testing #expect / #require"
            )
    return violations


def main() -> int:
    root = pathlib.Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT_ROOT
    violations: list[str] = []
    for path in _iter_swift_files(root):
        violations.extend(_find_violations(root, path))

    if violations:
        print("ERROR: banned Swift patterns found. See instruction/reference/SWIFT_STYLE.md.")
        for v in violations:
            print(f"  {v}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
