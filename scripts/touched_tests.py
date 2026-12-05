#!/usr/bin/env python3
"""The test files a change touches in one package: test files it changed, and tests named after a
module it changed (`post_diff.py` -> `test_post_diff.py`). Changed paths on stdin, repo-relative;
prints paths relative to the package. Stdlib only: the git hooks run it before any setup.

    git diff --cached --name-only | scripts/touched_tests.py civicpatch.org tests/unit
"""

import sys
from pathlib import Path, PurePosixPath


def touched_tests(changed: list[str], package: str, test_files: list[str]) -> list[str]:
    changed_in_package = [PurePosixPath(path).relative_to(package) for path in changed if path.startswith(f"{package}/")]
    names_wanted = {f"test_{path.stem}.py" for path in changed_in_package if path.suffix == ".py"}
    changed_set = {str(path) for path in changed_in_package}
    return sorted(
        test_file for test_file in test_files if test_file in changed_set or PurePosixPath(test_file).name in names_wanted
    )


def main() -> None:
    package, tests_dir = sys.argv[1], sys.argv[2]
    root = Path(__file__).resolve().parent.parent / package
    test_files = [str(path.relative_to(root)) for path in (root / tests_dir).rglob("test_*.py")]
    changed = [line.strip() for line in sys.stdin if line.strip()]
    for test_file in touched_tests(changed, package, test_files):
        print(test_file)


if __name__ == "__main__":
    main()
