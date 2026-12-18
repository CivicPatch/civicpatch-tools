import pytest
from shared.utils.issue_types import IssueType
from shared.utils.run_reports import GoverningLawReport, UnverifiedMark

from core.pipeline_run_issues.governing_law import quote_issue
from core.pipeline_run_issues.issue import ISSUE_ADAPTER, issue_of

pytestmark = pytest.mark.unit

_MARKS = [
    UnverifiedMark(title="Title III", chapter="41", source_url="https://gc.nh.gov/rsa/html/III/41/41-mrg.htm", quote="The mayor"),
    UnverifiedMark(title="Title III", chapter="44", source_url="https://gc.nh.gov/rsa/html/III/44/44-mrg.htm", quote="The council"),
]


def test_a_run_whose_quotes_all_matched_files_none():
    assert quote_issue(GoverningLawReport(law_version_ids=["v1"])) is None


def test_a_run_with_quotes_not_found_files_one_issue_listing_every_miss():
    issue = quote_issue(GoverningLawReport(law_version_ids=["v1"], unverified_marks=_MARKS))

    assert issue is not None
    assert issue.issue_type == IssueType.FORM_OF_GOVERNMENT_QUOTE_NOT_FOUND
    assert issue.data.unverified_marks == _MARKS


def test_a_stored_quote_miss_reads_back_as_itself():
    issue = quote_issue(GoverningLawReport(unverified_marks=_MARKS))
    assert issue is not None

    stored = issue.model_dump(mode="json")

    assert ISSUE_ADAPTER.validate_python(stored) == issue
    assert issue_of(IssueType.FORM_OF_GOVERNMENT_QUOTE_NOT_FOUND, issue.data) == issue
