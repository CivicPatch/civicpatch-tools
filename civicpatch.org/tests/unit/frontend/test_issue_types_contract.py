"""The frontend's copy of the issue types (src/frontend/schemas/issue-types.ts) against `IssueType`, so the
issues page can't lose a filter, a label or an owner when a type is added."""

import re
from pathlib import Path

import pytest

from shared.utils.issue_types import ISSUE_TYPES, REVIEWER, IssueType

_SCHEMAS = Path(__file__).parents[3] / "src/frontend/schemas"
_SOURCE = (_SCHEMAS / "issue-types.ts").read_text()
_PIPELINE_KINDS = (_SCHEMAS / "pipeline-kinds.ts").read_text().split("export const PipelineKind = {")[1].split("}")[0]
_ISSUE_TYPE_BLOCK = _SOURCE.split("export const ISSUE_TYPE = {")[1].split("}")[0]
_KNOWN_BLOCK = _SOURCE.split("export const KNOWN_ISSUE_TYPES = [")[1].split("];")[0]
_FILED_BY_BLOCK = _SOURCE.split("export const ISSUE_TYPE_FILED_BY")[1].split("};")[0]


@pytest.mark.unit
def test_the_frontend_names_every_issue_type():
    frontend = dict(re.findall(r'(\w+): "(\w+)"', _ISSUE_TYPE_BLOCK))
    assert frontend == {member.name: member.value for member in IssueType}


@pytest.mark.unit
def test_every_issue_type_has_a_label():
    labelled = set(re.findall(r"value: ISSUE_TYPE\.(\w+)", _KNOWN_BLOCK))
    assert labelled == {member.name for member in IssueType}


@pytest.mark.unit
def test_the_frontend_knows_who_files_each_issue_type():
    kind_values = dict(re.findall(r'(\w+): "(\w+)"', _PIPELINE_KINDS))
    frontend = {}
    for name, filed_by in re.findall(r"\[ISSUE_TYPE\.(\w+)\]: (\[[^\]]*\]|REVIEWER)", _FILED_BY_BLOCK):
        kinds = frozenset(kind_values[kind] for kind in re.findall(r"PipelineKind\.(\w+)", filed_by))
        frontend[name] = REVIEWER if filed_by == "REVIEWER" else kinds
    expected = {issue_type.name: info.filed_by for issue_type, info in ISSUE_TYPES.items()}
    assert frontend == expected
