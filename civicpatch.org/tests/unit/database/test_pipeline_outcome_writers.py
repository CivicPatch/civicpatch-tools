"""`pipeline_outcomes` is derived from runs and their issues, so every write to those has to refresh it.

The same scan as test_one_writer.py: each write to `pipeline_runs` or `pipeline_run_issues` is allow-listed by
file and statement, with an exact count, so a new write fails until someone checks it calls
`refresh_pipeline_outcomes`, and a deleted one fails until its entry goes.
"""

import os
import re

import pytest

from tests.unit.database.test_one_writer import _SRC, _source_files

THE_WRITER = "database/pipeline_outcome_refresh.py"

_WRITE = re.compile(r"\b(INSERT INTO|UPDATE|DELETE FROM)\s+(pipeline_runs|pipeline_run_issues)\b([^\n]*)")
_OUTCOME_WRITE = re.compile(r"\b(INSERT INTO|UPDATE|DELETE FROM)\s+pipeline_outcomes\b")

# (file, statement prefix): how many times it appears. Each one refreshes in its own transaction unless noted.
ALLOWED: dict[tuple[str, str], int] = {
    ("database/pipeline_runs.py", "INSERT INTO pipeline_runs"): 1,
    # update_pipeline_run_status and expire_stale_pipeline_runs.
    ("database/pipeline_runs.py", "UPDATE pipeline_runs"): 2,
    # No refresh: no outcome reads changeset_id.
    ("database/changesets.py", "UPDATE pipeline_runs SET changeset_id"): 1,
    ("database/issues.py", "INSERT INTO pipeline_run_issues"): 1,
    # supersede_prior_jurisdiction_issues. resolve_issue(s) name the table through sql.Identifier, so the scan
    # can't see them; they refresh too.
    ("database/issues.py", "UPDATE pipeline_run_issues"): 1,
    # supersede_earlier_law_issues.
    ("database/law_issues.py", "UPDATE pipeline_run_issues"): 1,
}


def _statements(path: str) -> list[str]:
    with open(path) as handle:
        text = handle.read()
    return [" ".join(f"{verb} {table}{rest}".split()) for verb, table, rest in _WRITE.findall(text)]


def _longest_allowed_prefix(relative: str, statement: str) -> str | None:
    matches = [prefix for (file, prefix) in ALLOWED if file == relative and statement.startswith(prefix)]
    return max(matches, key=len) if matches else None


@pytest.mark.unit
def test_every_run_and_issue_write_is_one_that_refreshes_the_outcomes():
    found: dict[tuple[str, str], int] = {}
    unexpected: list[str] = []
    for path in _source_files():
        relative = os.path.relpath(path, _SRC)
        for statement in _statements(path):
            prefix = _longest_allowed_prefix(relative, statement)
            if prefix is None:
                unexpected.append(f"{relative}: {statement}")
                continue
            found[(relative, prefix)] = found.get((relative, prefix), 0) + 1

    assert not unexpected, (
        "a new write to runs or their issues:\n  "
        + "\n  ".join(unexpected)
        + "\nCall refresh_pipeline_outcomes in its transaction, then allow-list it here."
    )
    assert found == ALLOWED, f"the allow-list no longer matches the code: expected {ALLOWED}, found {found}"


@pytest.mark.unit
def test_only_the_refresh_writes_the_outcomes():
    writers = []
    for path in _source_files():
        relative = os.path.relpath(path, _SRC)
        with open(path) as handle:
            if relative != THE_WRITER and _OUTCOME_WRITE.search(handle.read()):
                writers.append(relative)
    assert writers == [], f"pipeline_outcomes is written outside {THE_WRITER}: {writers}"
