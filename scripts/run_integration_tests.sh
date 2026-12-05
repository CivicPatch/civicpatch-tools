#!/usr/bin/env bash
# Only the integration tests a push touches (scripts/touched_tests.py): the whole suite per push
# took too long. The full suite stays `mise run tcp-integration`.
set -e
trap 'echo; echo "Integration tests failed. To skip: git push --no-verify"' ERR

changed=$(git diff --name-only --diff-filter=ACMR @{u}..HEAD 2>/dev/null || git diff --name-only --diff-filter=ACMR HEAD~1..HEAD)
tests=$(echo "$changed" | "$(dirname "$0")/touched_tests.py" civicpatch.org tests/integration)
[ -z "$tests" ] && exit 0

PYTEST_NO_TESTS=5
run() {
    mise run tcp-db-up
    mise run tcp-db-migrate
    mise run tcp -- -m integration $tests || [ $? = "$PYTEST_NO_TESTS" ]
}
# pre-commit holds hook output until the hook ends; /dev/tty shows progress live.
if { : > /dev/tty; } 2>/dev/null; then
    run > /dev/tty 2>&1
else
    run
fi
