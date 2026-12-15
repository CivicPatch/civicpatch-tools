"""The issue a collector run files, from the report it sends: pipeline 1's misses by kind of place,
pipeline 2's runs that read nothing, stopped at the cap or quoted no charter, and pipeline 3's
capped or short rosters."""

import pytest
from shared.schemas import Law, LawKind
from shared.utils.run_reports import CostCapDetail, GoverningLawReport, OrganizationsRunReport, PeopleRunReport, RunFailure, Shortfall, TriedReason, TriedUrl
from shared.utils.issue_types import IssueType
from shared.utils.statuses import PipelineRunKind

from decimal import Decimal

from core.pipeline_run_issues import governing_law, run_issue
from core.pipeline_run_issues.failures import crash_issue, settled_run_issue
from core.pipeline_run_issues.issue import MISMATCHED_DETAIL, PipelineErrorIssue, RosterMissIssue, TimeCapIssue, issue_of
from shared.utils.run_reports import ERROR_DETAIL_ADAPTER, FailureDetail, LastSeen, MissDetail, NavigationFailureDetail, NavigationFailureReason, TimeCapDetail
from core.pipeline_run_issues.governing_law import NO_LAW_NEEDS, LawNeeds, governing_law_issue
from shared.utils.run_reports import Missing
from core.pipeline_run_issues.organizations import organizations_issue
from core.pipeline_run_issues.people import people_issue

pytestmark = pytest.mark.unit


def _stored(issue):
    return issue.data.model_dump(mode="json", exclude_none=True)

_REFUSED = [TriedUrl(url="https://library.municode.com/or/carlton/codes/code_of_ordinances", reason=TriedReason.REFUSED)]
_NOT_THE_LAW = [TriedUrl(url="https://www.oaklandca.gov/charter", reason=TriedReason.NOT_THE_TARGET)]


def _report(uncollected: list[TriedUrl], law_version_ids=("statute-row",), part_failures=()) -> GoverningLawReport:
    return GoverningLawReport(
        law_version_ids=list(law_version_ids), tried=[*uncollected, *part_failures], uncollected=uncollected
    )


def test_every_law_collected_files_nothing():
    assert governing_law_issue(_report([], law_version_ids=("charter-row", "statute-row")), NO_LAW_NEEDS) is None


def test_a_law_not_collected_beside_others_is_a_law_not_found_naming_it():
    issue = governing_law_issue(_report(_NOT_THE_LAW), NO_LAW_NEEDS)

    assert issue is not None
    assert issue.issue_type == IssueType.GOVERNING_LAW_NOT_FOUND
    assert _stored(issue) == {"missing": Missing.LAW, "tried": [entry.model_dump(mode="json") for entry in _NOT_THE_LAW], "skipped_urls": [], "laws": [], "missing_kinds": []}


def test_a_law_whose_host_refused_us_is_source_blocked():
    issue = governing_law_issue(_report(_REFUSED), NO_LAW_NEEDS)

    assert issue is not None
    assert issue.issue_type == IssueType.SOURCE_BLOCKED


def test_a_law_a_host_kept_the_run_out_of_a_part_of_is_source_blocked_naming_the_law():
    code = "https://ecode360.com/MA2843"
    refused_part = TriedUrl(url="https://ecode360.com/print/MA2843?guid=1", reason=TriedReason.REFUSED)
    kept_out = [TriedUrl(url=code, reason=TriedReason.REFUSED)]

    issue = governing_law_issue(_report(kept_out, law_version_ids=("part-row",), part_failures=[refused_part]), NO_LAW_NEEDS)

    assert issue is not None
    assert issue.issue_type == IssueType.SOURCE_BLOCKED
    assert _stored(issue)["tried"] == [entry.model_dump(mode="json") for entry in kept_out]


def test_a_part_that_could_not_be_read_beside_stored_ones_files_nothing():
    failed_part = TriedUrl(url="https://ecode360.com/print/MA2843?guid=2", reason=TriedReason.FAILED)

    assert governing_law_issue(_report([], law_version_ids=("part-row",), part_failures=[failed_part]), NO_LAW_NEEDS) is None


def test_a_report_from_before_parts_were_tried_still_reads():
    report = GoverningLawReport.model_validate({"law_version_ids": ["part-row"], "skipped_urls": ["https://x.gov/part"]})

    assert governing_law_issue(report, NO_LAW_NEEDS) is None


def test_nothing_collected_is_missing_everything_even_with_no_law_to_try():
    issue = governing_law_issue(GoverningLawReport(), NO_LAW_NEEDS)

    assert issue is not None
    assert issue.issue_type == IssueType.GOVERNING_LAW_NOT_FOUND
    assert _stored(issue)["missing"] == Missing.EVERYTHING


def _needs(required_kinds: list[LawKind], *, state_statute_collected: bool = False) -> LawNeeds:
    return LawNeeds(required_kinds=required_kinds, state_statute_collected=state_statute_collected)


def test_a_place_with_no_law_of_its_own_files_nothing_once_its_states_statute_is_collected():
    assert governing_law_issue(GoverningLawReport(), _needs([], state_statute_collected=True)) is None


def test_a_place_reading_its_states_statute_still_files_its_own_missing_kind():
    issue = governing_law_issue(GoverningLawReport(), _needs([LawKind.CHARTER], state_statute_collected=True))

    assert issue is not None
    assert _stored(issue)["missing"] == Missing.LAW
    assert _stored(issue)["missing_kinds"] == [LawKind.CHARTER]


def test_a_place_reading_its_states_statute_still_files_its_own_unread_law():
    issue = governing_law_issue(GoverningLawReport(uncollected=_REFUSED), _needs([], state_statute_collected=True))

    assert issue is not None
    assert _stored(issue)["missing"] == Missing.LAW
    assert _stored(issue)["tried"] == [url.model_dump(mode="json") for url in _REFUSED]


def test_a_miss_names_the_laws_the_run_started_from():
    listed = Law(kind=LawKind.CHARTER, url="https://www.oaklandca.gov/charter")
    report = _report(_NOT_THE_LAW).model_copy(update={"laws": [listed]})

    issue = governing_law_issue(report, NO_LAW_NEEDS)

    assert issue is not None
    assert _stored(issue)["laws"] == [listed.model_dump(mode="json", exclude_none=True)]


_STATUTE = Law(kind=LawKind.STATUTE, url="https://gc.nh.gov/rsa/html/NHTOC/NHTOC-III-49-C.htm")
_CHARTER = Law(kind=LawKind.CHARTER, url="https://nashuanh.gov/charter.pdf")


def test_a_run_that_collected_everything_but_lacks_a_required_kind_files_a_miss_naming_the_kind():
    report = _report([]).model_copy(update={"laws": [_STATUTE]})

    issue = governing_law_issue(report, _needs([LawKind.CHARTER]))

    assert issue is not None
    assert issue.issue_type == IssueType.GOVERNING_LAW_NOT_FOUND
    assert _stored(issue)["missing_kinds"] == [LawKind.CHARTER]


def test_a_required_kind_the_place_has_files_nothing():
    report = _report([]).model_copy(update={"laws": [_STATUTE, _CHARTER]})

    assert governing_law_issue(report, _needs([LawKind.CHARTER])) is None


def test_the_reader_takes_a_pipeline_1_context_with_fields_it_does_not_need():
    data = _report(_REFUSED).model_dump(mode="json") | {"jurisdiction_ocdid": "ocd-jurisdiction/x", "config": {"name": "Malheur County"}}

    issue = governing_law.read(data, NO_LAW_NEEDS)

    assert issue is not None
    assert issue.issue_type == IssueType.SOURCE_BLOCKED


@pytest.mark.parametrize(
    "report,expected",
    [
        (OrganizationsRunReport(input_hash=None), IssueType.NO_GOVERNING_LAW),
        (OrganizationsRunReport(input_hash="7c21", stopped_at_cost_cap=True), IssueType.COST_CAP_REACHED),
    ],
)
def test_pipeline_2_files_when_it_read_nothing_or_stopped_at_the_cap(report: OrganizationsRunReport, expected: IssueType):
    issue = organizations_issue(report)

    assert issue is not None
    assert issue.issue_type == expected


def test_a_pipeline_2_run_that_read_and_asked_everything_files_nothing():
    assert organizations_issue(OrganizationsRunReport(input_hash="7c21")) is None


def test_a_capped_pipeline_2_run_says_which_roles_went_unasked_and_what_it_spent():
    cost_cap = CostCapDetail(spent_usd=Decimal("0.05"), cap_usd=Decimal("0.05"), unfinished=["clerk", "treasurer"])
    report = OrganizationsRunReport(input_hash="7c21", stopped_at_cost_cap=True, cost_cap=cost_cap)

    issue = organizations_issue(report)

    assert issue is not None
    assert _stored(issue) == {"spent_usd": "0.05", "cap_usd": "0.05", "unfinished": ["clerk", "treasurer"]}


def test_a_run_that_ended_in_error_files_pipeline_error_with_its_failure_whatever_its_kind():
    context = {
        "current_state": "ERROR",
        "failure": {"failed_state": "FIND_SOURCES", "error": "TimeoutError: crawl"},
        "data": _report(_REFUSED).model_dump(mode="json"),
    }

    issue = run_issue(PipelineRunKind.GOVERNING_LAW_COLLECTOR, context, NO_LAW_NEEDS)

    assert issue is not None
    assert issue.issue_type == IssueType.PIPELINE_ERROR
    assert _stored(issue) == {"error": "TimeoutError: crawl", "failed_state": "FIND_SOURCES"}


def test_a_run_that_ended_well_files_what_its_kind_reads():
    context = {"current_state": "SUCCESS", "data": {"input_hash": None}}

    issue = run_issue(PipelineRunKind.ORGANIZATIONS_COLLECTOR, context, NO_LAW_NEEDS)

    assert issue is not None
    assert issue.issue_type == IssueType.NO_GOVERNING_LAW


def test_a_crash_is_a_pipeline_error_naming_the_state_and_the_message():
    issue = crash_issue(RunFailure(failed_state="CRAWL_PAGE", error="RuntimeError: OPEN_ROUTER_TOKEN is not set"))
    assert issue is not None
    assert (issue.issue_type, _stored(issue)) == (
        IssueType.PIPELINE_ERROR,
        {"error": "RuntimeError: OPEN_ROUTER_TOKEN is not set", "failed_state": "CRAWL_PAGE"},
    )


def test_a_run_that_did_not_crash_has_no_crash_issue():
    assert crash_issue(None) is None


def test_a_capped_people_run_files_the_cap_and_not_its_shortfall():
    """One run, one fact: a capped run is already short and already says so."""
    issue = people_issue(PeopleRunReport(stopped_at_cost_cap=True, shortfall=Shortfall(found=1, expected=9)))

    assert issue is not None
    assert issue.issue_type == IssueType.COST_CAP_REACHED


def test_a_people_run_short_of_expectation_files_fewer_than_expected_with_the_counts():
    issue = people_issue(PeopleRunReport(shortfall=Shortfall(found=3, expected=6)))

    assert issue is not None
    assert issue.issue_type == IssueType.FEWER_THAN_EXPECTED
    assert _stored(issue) == {"found": 3, "expected": 6}


def test_a_people_run_neither_capped_nor_short_files_nothing():
    assert people_issue(PeopleRunReport()) is None


def test_a_detail_that_is_not_its_types_is_filed_as_a_pipeline_error_that_says_so():
    issue = issue_of(IssueType.DOMAIN_NAVIGATION_ERROR, FailureDetail(error="boom"))

    assert issue == PipelineErrorIssue(data=FailureDetail(error=MISMATCHED_DETAIL.format(issue_type=IssueType.DOMAIN_NAVIGATION_ERROR)))


def test_a_settled_run_keeps_where_it_was_last_seen_on_its_own_type():
    miss = MissDetail(missing=Missing.ROSTER, tried=[], skipped_urls=[])
    issue = settled_run_issue(IssueType.NO_ROSTER_FOUND, miss, LastSeen(status="SCRAPE_PAGE", progress=90))

    expected = miss.model_copy(update={"last_seen": LastSeen(status="SCRAPE_PAGE", progress=90)})
    assert issue == RosterMissIssue(issue_type=IssueType.NO_ROSTER_FOUND, data=expected)


def test_a_status_reports_navigation_detail_is_read_as_one():
    detail = ERROR_DETAIL_ADAPTER.validate_python({"failure_reason": NavigationFailureReason.HTTP_403, "failure_source": "403"})

    assert detail == NavigationFailureDetail(failure_reason=NavigationFailureReason.HTTP_403, failure_source="403")


def test_a_run_the_workflow_stopped_at_its_time_cap_files_the_cap_with_where_it_was_last_seen():
    detail = ERROR_DETAIL_ADAPTER.validate_python({"cap_minutes": 30})

    issue = settled_run_issue(IssueType.TIME_CAP_REACHED, detail, LastSeen(status="STORE_SOURCES"))

    assert issue == TimeCapIssue(data=TimeCapDetail(cap_minutes=30, last_seen=LastSeen(status="STORE_SOURCES")))
