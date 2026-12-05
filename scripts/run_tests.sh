#!/usr/bin/env bash
# Only the tests and files a commit touches (scripts/touched_tests.py): a whole suite per commit
# took too long. The full suites stay `mise run tcp`, `tpipes`, `pytest-shared`.
set -e
trap 'echo; echo "Tests failed. To skip: git commit --no-verify"' ERR

changed=$(git diff --cached --name-only --diff-filter=ACMR)
here=$(dirname "$0")

tests_in() { echo "$changed" | "$here/touched_tests.py" "$1" "$2"; }
# Only src/, as each pyrightconfig.json includes: a file named to pyright is checked even when excluded.
python_in() { echo "$changed" | grep "^$1/src/.*\.py$" | grep -v "^civicpatch\.org/src/frontend/" | sed "s|^$1/||" || true; }

PYTEST_NO_TESTS=5
failed=0
run() {
    local name=$1; shift
    local status=0
    output=$("$@" 2>&1) || status=$?
    if [ "$status" = 0 ] || [ "$status" = "$PYTEST_NO_TESTS" ]; then
        echo "$name: ok ($(echo "$output" | grep -E 'passed|no tests|[0-9]+ errors?' | tail -n 1))"
    else
        failed=1
        echo; echo "=== $name failed ==="; echo "$output"
    fi
}

api_tests=$(tests_in civicpatch.org tests/unit)
[ -n "$api_tests" ] && run tcp mise run tcp -- $api_tests
api_python=$(python_in civicpatch.org)
[ -n "$api_python" ] && run typecheck-cp mise run typecheck-cp -- $api_python

# tpipes names tests/unit itself, so a file list would run the whole suite beside it.
pipeline_tests=$(tests_in pipelines tests/unit)
[ -n "$pipeline_tests" ] && run tpipes bash -c "cd pipelines && uv run pytest $(echo $pipeline_tests)"
pipeline_python=$(python_in pipelines)
[ -n "$pipeline_python" ] && run typecheck-pipelines mise run typecheck-pipelines -- $pipeline_python

shared_tests=$(tests_in shared tests)
[ -n "$shared_tests" ] && run pytest-shared mise run pytest-shared -- $shared_tests
shared_python=$(python_in shared)
[ -n "$shared_python" ] && run typecheck-shared mise run typecheck-shared -- $shared_python

if [ "$failed" = "1" ]; then
    echo; echo "Tests failed. To skip: git commit --no-verify"
    exit 1
fi
exit 0
