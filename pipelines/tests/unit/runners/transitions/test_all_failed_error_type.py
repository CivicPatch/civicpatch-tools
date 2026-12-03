import pytest
from runners.pipeline03_people_collector.schemas import Link, LinkFrontier, LinkStatus
from runners.pipeline03_people_collector.transitions.main import _all_failed_detail, _all_failed_error_type, roster_miss
from runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02a_scrape_page.scrape_exceptions import NavigationFailureReason
from shared.utils.run_reports import MissDetail, Missing, NavigationFailureDetail, TriedReason, TriedUrl
from shared.utils.statuses import PipelineIssueType, PipelineRunErrorType


def _frontier(*links: Link) -> LinkFrontier:
    from shared.utils.url_utils import canonical_url
    return LinkFrontier(links={canonical_url(l.url): l for l in links})


def _error_link(failure_reason=None, url="https://example.com") -> Link:
    return Link(url=url, status=LinkStatus.ERROR.value, failure_reason=failure_reason)


@pytest.mark.unit
def test_all_navigation_errors_returns_domain_navigation_error():
    frontier = _frontier(
        _error_link(NavigationFailureReason.NET_TIMEOUT, "https://example.com/a"),
        _error_link(NavigationFailureReason.NET_TIMEOUT, "https://example.com/b"),
    )
    assert _all_failed_error_type(frontier) == PipelineRunErrorType.DOMAIN_NAVIGATION_ERROR


@pytest.mark.unit
def test_mixed_navigation_reasons_returns_domain_navigation_error():
    frontier = _frontier(
        _error_link(NavigationFailureReason.NET_TIMEOUT, "https://example.com/a"),
        _error_link(NavigationFailureReason.NET_DNS_FAILURE, "https://example.com/b"),
    )
    assert _all_failed_error_type(frontier) == PipelineRunErrorType.DOMAIN_NAVIGATION_ERROR


@pytest.mark.unit
def test_http_403_returns_domain_navigation_error():
    frontier = _frontier(_error_link(NavigationFailureReason.HTTP_403))
    assert _all_failed_error_type(frontier) == PipelineRunErrorType.DOMAIN_NAVIGATION_ERROR


@pytest.mark.unit
def test_no_failure_reason_returns_domain_inactive():
    frontier = _frontier(_error_link(failure_reason=None))
    assert _all_failed_error_type(frontier) == PipelineRunErrorType.DOMAIN_INACTIVE


@pytest.mark.unit
def test_no_error_links_returns_domain_inactive():
    frontier = _frontier(Link(url="https://example.com", status=LinkStatus.PREPROCESSED_NO_CONTENT.value))
    assert _all_failed_error_type(frontier) == PipelineRunErrorType.DOMAIN_INACTIVE


@pytest.mark.unit
def test_single_navigation_error_returns_domain_navigation_error():
    frontier = _frontier(_error_link(NavigationFailureReason.NET_TIMEOUT))
    assert _all_failed_error_type(frontier) == PipelineRunErrorType.DOMAIN_NAVIGATION_ERROR


@pytest.mark.unit
def test_every_page_kept_out_by_robots_txt_is_source_blocked():
    frontier = _frontier(
        _error_link(NavigationFailureReason.DISALLOWED_BY_ROBOTS, "https://example.com/a"),
        _error_link(NavigationFailureReason.DISALLOWED_BY_ROBOTS, "https://example.com/b"),
    )
    assert _all_failed_error_type(frontier) == PipelineIssueType.SOURCE_BLOCKED


@pytest.mark.unit
def test_some_pages_kept_out_by_robots_txt_among_other_failures_is_a_navigation_error():
    frontier = _frontier(
        _error_link(NavigationFailureReason.DISALLOWED_BY_ROBOTS, "https://example.com/a"),
        _error_link(NavigationFailureReason.NET_TIMEOUT, "https://example.com/b"),
    )
    assert _all_failed_error_type(frontier) == PipelineRunErrorType.DOMAIN_NAVIGATION_ERROR


@pytest.mark.unit
def test_robots_refusing_every_link_names_each_as_the_roster_kept_out():
    frontier = _frontier(
        _error_link(NavigationFailureReason.DISALLOWED_BY_ROBOTS, "https://example.com/a"),
        _error_link(NavigationFailureReason.DISALLOWED_BY_ROBOTS, "https://example.com/b"),
    )
    refused = [TriedUrl(url=url, reason=TriedReason.DISALLOWED_BY_ROBOTS) for url in ("https://example.com/a", "https://example.com/b")]
    assert _all_failed_detail(PipelineIssueType.SOURCE_BLOCKED, frontier) == MissDetail(missing=Missing.ROSTER, tried=refused, skipped_urls=[])


@pytest.mark.unit
def test_a_navigation_error_carries_its_first_links_failure():
    frontier = _frontier(_error_link(NavigationFailureReason.NET_TIMEOUT, "https://example.com/a"))
    detail = _all_failed_detail(PipelineRunErrorType.DOMAIN_NAVIGATION_ERROR, frontier)
    assert detail == NavigationFailureDetail(failure_reason=NavigationFailureReason.NET_TIMEOUT)


@pytest.mark.unit
def test_an_inactive_domain_names_each_url_and_how_it_ended():
    frontier = _frontier(
        _error_link(url="https://example.com/a"),
        Link(url="https://example.com/b", status=LinkStatus.PREPROCESSED_NO_CONTENT.value),
    )
    tried = [
        TriedUrl(url="https://example.com/a", reason=TriedReason.FAILED),
        TriedUrl(url="https://example.com/b", reason=TriedReason.NOT_THE_TARGET),
    ]
    detail = _all_failed_detail(PipelineRunErrorType.DOMAIN_INACTIVE, frontier)
    assert detail == MissDetail(missing=Missing.ROSTER, tried=tried, skipped_urls=[])


@pytest.mark.unit
def test_a_roster_miss_counts_a_pending_url_as_skipped_not_tried():
    frontier = _frontier(
        Link(url="https://example.com/read", status=LinkStatus.DONE.value),
        Link(url="https://example.com/later", status=LinkStatus.PENDING.value),
    )
    detail = roster_miss(frontier)
    assert detail.tried == [TriedUrl(url="https://example.com/read", reason=TriedReason.NOT_THE_TARGET)]
    assert detail.skipped_urls == ["https://example.com/later"]
