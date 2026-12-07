from enum import Enum, StrEnum
from typing import Dict, List, Optional, TypeAlias

from domain.pipeline_run_context import PipelineRunContext
from pydantic import BaseModel, ConfigDict, Field
from shared.schemas import (
    ExtractedPersonRecord,
    KnownOrganization,
    PersonSourceRecord,
    PipelineRunConfig,
    RoleConfig,
)
from shared.utils.run_reports import ErrorDetail, PeopleRunReport
from shared.utils.statuses import PipelineRunStatus

from .steps.step_02_crawl_page.step_02a_scrape_page.scrape_exceptions import (
    NavigationFailureReason,
)
from .steps.step_02_crawl_page.step_02c_process_page_content.heuristics_failure import (
    HeuristicsFailure,
)


class PeopleCollectorStep(StrEnum):
    """The people collector's own steps; the lifecycle every pipeline shares is `PipelineRunStatus`."""

    RESEARCH_MUNICIPALITY = "RESEARCH_MUNICIPALITY"
    CRAWL_PAGE = "CRAWL_PAGE"
    CLEANUP = "CLEANUP"
    REVIEW_OUTPUT = "REVIEW_OUTPUT"
    SAVE_OUTPUT = "SAVE_OUTPUT"
    SEND_SUCCESS = "SEND_SUCCESS"
    FIND_JURISDICTION_URL = "FIND_JURISDICTION_URL"


PeopleCollectorState = PipelineRunStatus | PeopleCollectorStep


class OrganizationProgress(BaseModel):
    """How far one organization's roster is along, when a jurisdiction has several."""

    organization_id: str
    required: int
    found: int


class OrganizationShortfall(BaseModel):
    """What the frontier ranks an organization's links by."""

    organization_id: str
    # 0 when done, 1 when nobody is found yet.
    shortfall: float
    terms: List[str]
    missing_terms: List[str]


class ProgressState(BaseModel):
    required_data: int = 0
    current_data: int = 0
    has_target_roles: bool = False
    has_target_divisions: bool = False
    # One entry per organization when there are several; empty means the flat fields above decide.
    organizations: List[OrganizationProgress] = []


class LinkStatus(Enum):
    PENDING = "pending"
    SCRAPED = "scraped"
    PREPROCESSED = "preprocessed"
    PREPROCESSED_NO_CONTENT = "preprocessed_no_content"
    PROCESSED_IRRELEVANT = "processed_irrelevant"
    PROCESSED_HEURISTICS_FAIL = "processed_heuristics_fail"
    DONE = "done"
    ERROR = "error"


class Link(BaseModel):
    url: str
    status: str  # LinkStatus value
    folder_name: str = ""
    num_references: int = 0
    # A page the caller named; the queue keeps these ahead of every discovered link.
    is_source_url: bool = False
    comment: Optional[str] = None
    text: Optional[str] = None
    failure_reason: Optional[NavigationFailureReason] = None  # set when status=ERROR
    failure_source: Optional[str] = None  # raw Playwright/Chromium detail string
    visit_order: Optional[int] = None  # 1 = first page scraped, 2 = second, etc.
    attempts: int = 0  # scrape attempts spent, including the ones that failed
    # One per extraction attempt that failed, across every organization; set even if a retry passed.
    heuristics_failures: List[HeuristicsFailure] = []
    # Organizations the relevance checks said this page carries people for; a fact about the
    # page, set even when extraction then failed, so it is not by itself proof of a read.
    organization_ids: List[str] = []
    # None on each of these means the page never got that far.
    is_relevant: Optional[bool] = None
    # What the LLM proposed, before our own filtering, which depends on the run so far.
    relevant_urls: Optional[List[str]] = None
    page_hash: Optional[str] = None
    prompt_hash: Optional[str] = None
    # Set when both hashes matched a published row: the verdict and records came from the row
    # where the LLM last actually read the page, and no LLM call ran for it this time.
    unchanged_since_source_page_id: Optional[str] = None


class LinkFrontier(BaseModel):
    """Encapsulates the link dict and pending queue so they always stay in sync."""

    model_config = ConfigDict(frozen=True)

    links: Dict[str, "Link"] = {}  # canonical_url(link.url) → Link
    queue: List[str] = []  # canonical URLs of PENDING links, priority-sorted

    @classmethod
    def from_urls(cls, urls: List[str]) -> "LinkFrontier":
        from shared.utils.url_utils import canonical_url, format_url

        links = {}
        queue = []
        for url in urls:
            key = canonical_url(url)
            if key not in links:
                links[key] = Link(url=format_url(url), status=LinkStatus.PENDING.value)
                queue.append(key)
        return cls(links=links, queue=queue)

    # ── Queries ────────────────────────────────────────────────────────────────

    def get(self, url: str) -> Optional["Link"]:
        from shared.utils.url_utils import canonical_url

        return self.links.get(canonical_url(url))

    def status_of(self, url: str) -> Optional["LinkStatus"]:
        link = self.get(url)
        return LinkStatus(link.status) if link else None

    def next_pending(self) -> Optional["Link"]:
        return self.links[self.queue[0]] if self.queue else None

    def next_with_status(self, status: "LinkStatus") -> Optional["Link"]:
        if status == LinkStatus.PENDING:
            return self.next_pending()
        return next((l for l in self.links.values() if l.status == status.value), None)

    def all_with_status(self, statuses: List["LinkStatus"]) -> List["Link"]:
        vals = {s.value for s in statuses}
        return [l for l in self.links.values() if l.status in vals]

    def __len__(self) -> int:
        return len(self.links)

    def __bool__(self) -> bool:
        return bool(self.links)

    # ── Mutations (return new LinkFrontier) ────────────────────────────────────

    def add(self, urls: List[str]) -> "LinkFrontier":
        from shared.utils.url_utils import canonical_url, format_url

        new_links = dict(self.links)
        new_queue = list(self.queue)
        for url in urls:
            key = canonical_url(url)
            if key not in new_links:
                new_links[key] = Link(
                    url=format_url(url), status=LinkStatus.PENDING.value
                )
                new_queue.append(key)
        return self.model_copy(update={"links": new_links, "queue": new_queue})

    def add_front(self, urls: List[str]) -> "LinkFrontier":
        """Add at the head of the queue, so these are scraped before anything already pending.

        For caller-supplied source URLs. Someone naming the page the roster is on is the
        strongest signal the pipeline gets, and it should not queue behind the jurisdiction's
        homepage — which is seeded first and otherwise wins by being there earlier.
        """
        from shared.utils.url_utils import canonical_url, format_url

        new_links = dict(self.links)
        added = []
        for url in urls:
            key = canonical_url(url)
            if key not in new_links:
                new_links[key] = Link(
                    url=format_url(url),
                    status=LinkStatus.PENDING.value,
                    is_source_url=True,
                )
                added.append(key)
        return self.model_copy(update={"links": new_links, "queue": added + self.queue})

    def dequeue(self, url: str) -> "LinkFrontier":
        from shared.utils.url_utils import canonical_url

        key = canonical_url(url)
        return self.model_copy(update={"queue": [k for k in self.queue if k != key]})

    def requeue(self, url: str, **updates) -> "LinkFrontier":
        """Send a link back to the tail of the queue, pending again.

        For a transient scrape failure: the pages already queued ahead of it are the delay,
        so a site that stalls for a few minutes gets retried once the crawl has moved on.
        """
        from shared.utils.url_utils import canonical_url

        key = canonical_url(url)
        if key not in self.links:
            return self
        new_link = self.links[key].model_copy(
            update={"status": LinkStatus.PENDING.value, **updates}
        )
        return self.model_copy(
            update={
                "links": {**self.links, key: new_link},
                "queue": [k for k in self.queue if k != key] + [key],
            }
        )

    def update_link(self, lookup_url: str, **updates) -> "LinkFrontier":
        from shared.utils.url_utils import canonical_url

        key = canonical_url(lookup_url)
        if key not in self.links:
            return self
        return self.model_copy(
            update={
                "links": {**self.links, key: self.links[key].model_copy(update=updates)}
            }
        )

    def mark_status(self, url: str, status: "LinkStatus", **extra) -> "LinkFrontier":
        from shared.utils.url_utils import canonical_url

        key = canonical_url(url)
        if key not in self.links:
            return self
        new_link = self.links[key].model_copy(update={"status": status.value, **extra})
        new_links = {**self.links, key: new_link}
        new_queue = (
            [k for k in self.queue if k != key]
            if status != LinkStatus.PENDING
            else self.queue
        )
        return self.model_copy(update={"links": new_links, "queue": new_queue})


class PeopleArrayLLMResponseSchema(BaseModel):
    people: List[ExtractedPersonRecord]
    # thought: str


class RelevantPageResponseSchema(BaseModel):
    is_relevant: bool
    relevant_urls: List[str] = []


OtherNamesByCanonicalName: TypeAlias = Dict[
    str, List[str]
]  # Canonical name to other names found while scraping
PeopleByName: TypeAlias = Dict[str, List[PersonSourceRecord]]


class ResearchedPerson(BaseModel):
    """A name research turned up, and the office it named them under.

    `label` is verbatim, the same contract `ExtractedPersonRecord.label` holds: one string as the
    source writes it, undecomposed.

    Nothing parses it here. On a jurisdiction cp.org has already published, posts *are* the
    parsed answer and this path does not run at all; on a cold start the label is a search
    term, which needs no structure.
    """

    name: str
    label: str = ""
    # The organization research says they sit on, as it names it; matched to ours by name.
    organization: str = ""


class ExpectedMembership(BaseModel):
    """Someone a scrape expects to find: one per known post, else one per person research named.
    How many of them there are, their roles and their divisions are the scrape's progress target."""

    organization_id: str
    # What two expected memberships are compared by: their labels can word one role two ways.
    role_id: str
    # Search wording: a post's label can be what its organization calls the role, so count by `role_id`.
    role_label: str
    # As `divisions.filter_divisions` gives it ("ward 3"); None for an at-large post.
    division: Optional[str] = None
    # Markers naming no division ("Position 1"): search wording only, never a progress target.
    designations: List[str] = []


class ResearchMunicipalityStep(BaseModel):
    # Who research thinks holds which office, labels verbatim. Only the cold-start path fills
    # it: once cp.org has posts, they are the same answer already parsed.
    researched: List[ResearchedPerson] = []
    # The organizations and their posts; empty on a first scrape.
    known_organizations: List[KnownOrganization] = []
    expected_memberships: List[ExpectedMembership] = []
    identities: dict[
        str, list[str]
    ] = {}  # canonical name to list of other names/aliases
    source_urls: list[str] = []


class PreprocessPageContentStep(BaseModel):
    elapsed_times: List[int] = []
    total_elapsed_time_seconds: int = 0
    average_elapsed_time_seconds: int = 0


class ProcessPageContentStep(BaseModel):
    # Grouped by the name the page gave, because extraction fills it one page at a time.
    records: PeopleByName = {}

    def all_records(self) -> List[PersonSourceRecord]:
        return [record for group in self.records.values() for record in group]

    progress: ProgressState = ProgressState(
        required_data=0,
        current_data=0,
        has_target_roles=False,
        has_target_divisions=False,
    )


class CrawlPageResult(BaseModel):
    frontier: LinkFrontier
    final_url: str
    # The steps after this page; a step the page stopped before is carried over from the context.
    preprocess_page_content_step: Optional[PreprocessPageContentStep]
    process_page_content_step: ProcessPageContentStep


class FindJurisdictionUrlStep(BaseModel):
    discovered_url: Optional[str] = None


class OfficialJurisdictionUrlResponseSchema(BaseModel):
    is_official_jurisdiction_url: bool


class MaybeSendToGitHubStep(BaseModel):
    status: str
    response_status_code: Optional[int] = None
    response_text: Optional[str] = None


class PeopleCollectorData(PeopleRunReport):
    jurisdiction_ocdid: str

    # Can be overridden with data source configs
    config: PipelineRunConfig

    role_config: Optional[RoleConfig] = Field(default=None, exclude=True)

    frontier: LinkFrontier = Field(default_factory=LinkFrontier)

    research_municipality_step: Optional[ResearchMunicipalityStep] = None
    preprocess_page_content_step: Optional[PreprocessPageContentStep] = None
    # Empty until research sets the expected count; nothing reads it before then.
    process_page_content_step: ProcessPageContentStep = ProcessPageContentStep()
    find_jurisdiction_url_step: Optional[FindJurisdictionUrlStep] = None
    send_success_step: Optional[MaybeSendToGitHubStep] = None
    send_error_step: Optional[MaybeSendToGitHubStep] = None
    error_step: Optional[str] = None
    error_detail: Optional[ErrorDetail] = None
    # Why the crawl stopped early, when it did. Not an error — the run goes on to succeed with
    # whatever it has — but a cost-cap stop becomes an issue on the changeset, so the reason has
    # to survive from the crawl loop to `review_output_transition`.
    stop_reason: Optional[str] = None


class PeopleCollectorContext(
    PipelineRunContext[PeopleCollectorData, PeopleCollectorState]
):
    pass
