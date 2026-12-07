"""What a collector run reports at its end, the part of its context cp.org reads to file the run's issue.
Each pipeline's own data model extends these, so the fields that cross the boundary are defined once."""

from decimal import Decimal
from enum import StrEnum
from typing import Generic, List, Optional, TypeVar, Union

from pydantic import BaseModel, TypeAdapter
from shared.schemas import FoundBy, LawSource
from shared.utils.layered_config import GovernedBy


class TriedReason(StrEnum):
    REFUSED = "refused"
    CHALLENGED = "challenged"
    DISALLOWED_BY_ROBOTS = "disallowed_by_robots"
    OFF_LIMITS = "off_limits"
    FAILED = "failed"
    NOT_THE_TARGET = "not_the_target"
    # The place's own site, crawled to its budget without finding what was searched for.
    SITE_CRAWLED = "site_crawled"


# A host that kept us out: the law may well be there.
BLOCKED_REASONS = frozenset({TriedReason.REFUSED, TriedReason.CHALLENGED, TriedReason.DISALLOWED_BY_ROBOTS})


class TriedUrl(BaseModel):
    url: str
    reason: TriedReason


class LastSeen(BaseModel):
    """Where a run the workflow had to settle was last seen, since nothing else explains it."""

    status: str
    progress: Optional[int] = None


class IssueDetail(BaseModel):
    """What every issue's data holds, whatever its type."""

    last_seen: Optional[LastSeen] = None


class NoDetail(IssueDetail):
    pass


class Missing(StrEnum):
    CHARTER = "charter"
    EVERYTHING = "everything"
    ROSTER = "roster"


class MissDetail(IssueDetail):
    """What a person resolving a governing-law miss needs: what is missing and every url tried."""

    missing: Missing
    tried: List[TriedUrl]
    skipped_urls: List[str]
    # The place's law sources the run started from: which link or list said what should have been found.
    law_sources: List[LawSource] = []


class NavigationFailureReason(StrEnum):
    # Network Layer (Browser-level issues)
    NET_TIMEOUT = "navigation_failure_net_timeout"
    NET_DNS_FAILURE = "navigation_failure_net_dns_failure"
    NET_CONNECTION_REFUSED = "navigation_failure_net_connection_refused"
    NET_ABORTED = "navigation_failure_net_aborted"
    NET_BLOCKED_BY_CLIENT = "navigation_failure_net_blocked_by_client"
    
    # HTTP Layer (Server-level responses)
    HTTP_403 = "navigation_failure_http_403"
    HTTP_429 = "navigation_failure_http_429"
    HTTP_5XX = "navigation_failure_http_5xx"
    
    # Ours: the host's robots.txt keeps our bot out, or the url is no public web address.
    DISALLOWED_BY_ROBOTS = "navigation_failure_disallowed_by_robots"
    OFF_LIMITS = "navigation_failure_off_limits"

    # Fallback
    UNKNOWN = "navigation_failure_unknown"


class NavigationFailureDetail(IssueDetail):
    failure_reason: NavigationFailureReason
    # The browser's own words for it, when it gave any.
    failure_source: Optional[str] = None


class GoverningLawSearch(BaseModel):
    """How a finder answered, without the texts it found."""

    found_by: FoundBy
    classification: Optional[str]
    # Urls the search rejected, for the issue when nothing confirms; empty for the other finders.
    tried: List[TriedUrl] = []


TSearch = TypeVar("TSearch", bound=GoverningLawSearch)


class GoverningLawRunReport(BaseModel, Generic[TSearch]):
    answer: Optional[TSearch] = None
    charter_source_page_ids: List[str] = []
    general_law_source_page_ids: List[str] = []
    # Urls a host refused (403, 429), or that stayed empty even by browser. Never retried.
    skipped_urls: List[str] = []
    # How the place's classification is governed, from the state's config; None with no classification.
    governed_by: Optional[GovernedBy] = None
    # A `charter` law source names the place as chartered: a list or a person said so.
    charter_listed: bool = False
    law_sources: List[LawSource] = []

    @property
    def stored_anything(self) -> bool:
        return bool(self.charter_source_page_ids or self.general_law_source_page_ids)

    @property
    def blocked(self) -> bool:
        return self.answer is not None and any(tried.reason in BLOCKED_REASONS for tried in self.answer.tried)


# What cp.org reads: the search without a pipeline's own fields.
GoverningLawReport = GoverningLawRunReport[GoverningLawSearch]


class CostCapDetail(IssueDetail):
    """`cost_cap_reached`'s detail in every pipeline: the spend against the cap, and the work left undone
    (pipeline 2's unasked role ids; pipeline 3's uncrawled pages, when it moves over)."""

    spent_usd: Decimal
    cap_usd: Decimal
    unfinished: List[str] = []


class OrganizationsRunReport(BaseModel):
    # The hash of what the run read and asked; None when there was no law to read.
    input_hash: Optional[str] = None
    # The run's cap was reached before every question was asked; `cost_cap` says what was left.
    stopped_at_cost_cap: bool = False
    cost_cap: Optional[CostCapDetail] = None
    # Where the charter governs and no post quotes it: the stored charter pages, which are not the charter.
    unquoted_charter_urls: List[str] = []


class Shortfall(IssueDetail):
    found: int
    expected: int


class PeopleRunReport(BaseModel):
    stopped_at_cost_cap: bool = False
    cost_cap: Optional[CostCapDetail] = None
    # Short of the roster it expected by more than the crawl's own tolerance; None when it was not.
    shortfall: Optional[Shortfall] = None


class FailureDetail(IssueDetail):
    # `error` is what the issues page shows for a run-level issue.
    error: str
    failed_state: Optional[str] = None
    # An error step a run reported that is no issue type, kept so the issue still says it.
    reported_error_step: Optional[str] = None


# The detail a run's status report may carry with its error: the workflow's failure, or what pipeline 3 found.
ErrorDetail = Union[FailureDetail, NavigationFailureDetail, MissDetail]
ERROR_DETAIL_ADAPTER: TypeAdapter[ErrorDetail] = TypeAdapter(ErrorDetail)


class RunFailure(BaseModel):
    """Why a run ended in error: the state whose step raised, and what it raised."""

    failed_state: str
    error: str


class RunOutcome(BaseModel):
    """Every run's context, whatever its pipeline: how it ended."""

    current_state: str
    failure: Optional[RunFailure] = None
