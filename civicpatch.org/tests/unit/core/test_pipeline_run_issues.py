"""The issue a collector run files, from the report it sends: pipeline 1's misses by kind of place,
pipeline 2's runs that read nothing, stopped at the cap or quoted no charter, and pipeline 3's
capped or short rosters."""

import pytest
from shared.schemas import FoundBy, LawSource, LawSourceKind
from shared.utils.layered_config import GovernedBy
from shared.utils.run_reports import CostCapDetail, GoverningLawReport, GoverningLawSearch, OrganizationsRunReport, PeopleRunReport, RunFailure, Shortfall, TriedReason, TriedUrl
from shared.utils.issue_types import IssueType
from shared.utils.statuses import PipelineRunKind

from decimal import Decimal

from core.pipeline_run_issues import ISSUE_READERS, run_issue
from core.pipeline_run_issues.failures import crash_issue, settled_run_issue
from core.pipeline_run_issues.issue import MISMATCHED_DETAIL, PipelineErrorIssue, RosterMissIssue, issue_of
from shared.utils.run_reports import ERROR_DETAIL_ADAPTER, FailureDetail, LastSeen, MissDetail, NavigationFailureDetail, NavigationFailureReason
from core.pipeline_run_issues.governing_law import governing_law_issue
from shared.utils.run_reports import Missing
from core.pipeline_run_issues.organizations import organizations_issue
from core.pipeline_run_issues.people import people_issue

pytestmark = pytest.mark.unit


def _stored(issue):
    return issue.data.model_dump(mode="json", exclude_none=True)

_COUNTY = GovernedBy.CHARTER_ELSE_GENERAL_LAW
_CITY = GovernedBy.CHARTER
_TOWN = GovernedBy.CHARTER_OR_GENERAL_LAW
_CRAWLED = [TriedUrl(url="http://www.malheurco.org", reason=TriedReason.SITE_CRAWLED)]
_REFUSED = [TriedUrl(url="https://library.municode.com/or/carlton/codes/code_of_ordinances", reason=TriedReason.REFUSED)]


def _report(
    governed_by: GovernedBy, tried: list[TriedUrl], charter_ids=(), general_law_ids=("statute-row",), found_by=FoundBy.SEARCH, charter_listed=False
) -> GoverningLawReport:
    return GoverningLawReport(
        answer=GoverningLawSearch(found_by=found_by, classification="place", tried=tried),
        charter_source_page_ids=list(charter_ids),
        general_law_source_page_ids=list(general_law_ids),
        governed_by=governed_by,
        charter_listed=charter_listed,
    )


def test_a_listed_charter_city_whose_clean_search_found_none_is_not_found():
    """Adelanto: the state's list names its charter, the search found only the general law."""
    issue = governing_law_issue(_report(GovernedBy.CHARTER_ELSE_GENERAL_LAW, _CRAWLED, charter_listed=True))

    assert issue is not None
    assert issue.issue_type == IssueType.GOVERNING_LAW_NOT_FOUND
    assert _stored(issue)["missing"] == Missing.CHARTER


def test_a_miss_names_the_law_sources_the_run_started_from():
    listed = LawSource(kind=LawSourceKind.CHARTER, listed_by="CA DIR compliant charter cities", listed_by_url="https://dir.ca.gov/charters.pdf")
    report = _report(GovernedBy.CHARTER_ELSE_GENERAL_LAW, _CRAWLED, charter_listed=True).model_copy(update={"law_sources": [listed]})

    issue = governing_law_issue(report)

    assert issue is not None
    assert _stored(issue)["law_sources"] == [listed.model_dump(mode="json", exclude_none=True)]


def test_a_listed_charter_city_whose_charter_was_found_files_nothing():
    assert governing_law_issue(_report(GovernedBy.CHARTER_ELSE_GENERAL_LAW, _CRAWLED, charter_ids=("charter-row",), charter_listed=True)) is None


def test_a_county_with_no_charter_found_by_a_clean_search_reads_the_general_law_with_no_issue():
    assert governing_law_issue(_report(_COUNTY, _CRAWLED)) is None


def test_a_town_that_may_have_a_charter_and_a_clean_search_found_none_files_no_issue():
    # Most of Maine's towns have none; flagging each would hold them all out of the scrape pool.
    assert governing_law_issue(_report(_TOWN, _CRAWLED)) is None


def test_a_town_that_may_have_a_charter_and_whose_search_was_refused_is_source_blocked():
    issue = governing_law_issue(_report(_TOWN, _REFUSED))

    assert issue is not None
    assert issue.issue_type == IssueType.SOURCE_BLOCKED
    assert _stored(issue)["missing"] == Missing.CHARTER


def test_a_county_whose_search_was_refused_is_source_blocked():
    issue = governing_law_issue(_report(_COUNTY, _REFUSED))

    assert issue is not None
    assert issue.issue_type == IssueType.SOURCE_BLOCKED
    assert _stored(issue) == {"missing": Missing.CHARTER, "tried": [entry.model_dump(mode="json") for entry in _REFUSED], "skipped_urls": [], "law_sources": []}


def test_a_city_that_kept_a_page_but_was_kept_out_of_its_charter_pdf_is_source_blocked():
    """Estacada: a city manager page kept, `CityCharter.pdf` disallowed by robots.txt."""
    blocked = [TriedUrl(url="https://www.cityofestacada.org/wp-content/uploads/CityCharter.pdf", reason=TriedReason.DISALLOWED_BY_ROBOTS)]

    issue = governing_law_issue(_report(_CITY, blocked, charter_ids=("city-manager-page",)))

    assert issue is not None
    assert issue.issue_type == IssueType.SOURCE_BLOCKED
    assert _stored(issue)["tried"] == [entry.model_dump(mode="json") for entry in blocked]


def test_a_blocked_charter_link_in_a_general_law_place_files_nothing():
    unread = [TriedUrl(url="https://www.example.gov/charter.pdf", reason=TriedReason.DISALLOWED_BY_ROBOTS)]

    assert governing_law_issue(_report(GovernedBy.GENERAL_LAW, unread, charter_ids=("page",))) is None


def test_a_city_where_every_place_has_a_charter_and_none_was_found_is_not_found():
    issue = governing_law_issue(_report(_CITY, _CRAWLED))

    assert issue is not None
    assert issue.issue_type == IssueType.GOVERNING_LAW_NOT_FOUND
    assert _stored(issue)["missing"] == Missing.CHARTER


def test_a_city_whose_search_was_refused_is_source_blocked():
    issue = governing_law_issue(_report(_CITY, _REFUSED))

    assert issue is not None
    assert issue.issue_type == IssueType.SOURCE_BLOCKED


def test_a_city_whose_search_tried_nothing_is_not_found():
    # No website on record and no url from the search: Oregon's 38 small cities, 2026-11-06.
    issue = governing_law_issue(_report(_CITY, [], general_law_ids=()))

    assert issue is not None
    assert issue.issue_type == IssueType.GOVERNING_LAW_NOT_FOUND
    assert _stored(issue)["missing"] == Missing.EVERYTHING


def test_a_found_charter_files_nothing():
    assert governing_law_issue(_report(_CITY, _CRAWLED, charter_ids=("charter-row",))) is None


def test_a_state_index_naming_no_charter_is_an_answer():
    assert governing_law_issue(_report(_CITY, [], found_by=FoundBy.STATE_INDEX)) is None


def test_nothing_stored_at_all_is_missing_everything_whatever_the_place():
    issue = governing_law_issue(_report(_COUNTY, _CRAWLED, general_law_ids=()))

    assert issue is not None
    assert _stored(issue)["missing"] == Missing.EVERYTHING
    assert issue.issue_type == IssueType.GOVERNING_LAW_NOT_FOUND


def test_a_run_that_never_searched_files_nothing():
    assert governing_law_issue(GoverningLawReport()) is None


def test_the_reader_takes_a_pipeline_1_context_with_fields_it_does_not_need():
    data = _report(_COUNTY, _REFUSED).model_dump(mode="json") | {"jurisdiction_ocdid": "ocd-jurisdiction/x", "config": {"name": "Malheur County"}}

    issue = ISSUE_READERS[PipelineRunKind.GOVERNING_LAW_COLLECTOR](data)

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


def test_a_pipeline_2_run_whose_charter_no_post_quotes_files_the_charter_as_not_found():
    report = OrganizationsRunReport(input_hash="7c21", unquoted_charter_urls=["https://www.cityofestacada.org/departments/administration/city-manager/"])

    issue = organizations_issue(report)

    assert issue is not None
    assert issue.issue_type == IssueType.GOVERNING_LAW_NOT_FOUND
    assert _stored(issue) == {
        "missing": Missing.CHARTER.value,
        "tried": [{"url": "https://www.cityofestacada.org/departments/administration/city-manager/", "reason": "not_the_target"}],
        "skipped_urls": [],
        "law_sources": [],
    }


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
        "data": _report(_CITY, _CRAWLED).model_dump(mode="json"),
    }

    issue = run_issue(PipelineRunKind.GOVERNING_LAW_COLLECTOR, context)

    assert issue is not None
    assert issue.issue_type == IssueType.PIPELINE_ERROR
    assert _stored(issue) == {"error": "TimeoutError: crawl", "failed_state": "FIND_SOURCES"}


def test_a_run_that_ended_well_files_what_its_kind_reads():
    context = {"current_state": "SUCCESS", "data": {"input_hash": None}}

    issue = run_issue(PipelineRunKind.ORGANIZATIONS_COLLECTOR, context)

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
