import re
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum, StrEnum
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from shared.utils.email_utils import is_valid_email
from shared.utils.phone_utils import normalize_phone_number
from shared.utils.url_utils import is_web_url, refuse_non_web_url
from shared.utils.statuses import OrganizationPlacedBy


class PersonBase(BaseModel):
    """`people` columns, minus `source_urls` and `updated_at` — the subclasses disagree on
    whether those are required, and pyright rejects narrowing them in a subclass."""

    id: str = ""
    name: str
    other_names: List[str] = []
    phones: List[str] = []
    emails: List[str] = []
    urls: List[str] = []
    image: Optional[str] = None
    cdn_image: Optional[str] = None
    jurisdiction_ocdid: str


class SubmittedPersonRecord(PersonBase):
    """One person record a human submitted. The validators below normalise as well as check."""

    label: str = ""
    labels: List[str] = []
    division_ocdid: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    role_id: Optional[str] = None
    unmatched_text: List[str] = []
    source_urls: List[str]
    # A reviewer's pick. Never set by the pipeline, which reports labels and nothing else.
    post_id: Optional[str] = None

    @field_validator("start_date")
    @classmethod
    def validate_start_date(cls, v):
        if v is None:
            return v
        patterns = [r"^\d{4}$", r"^\d{4}-\d{2}$", r"^\d{4}-\d{2}-\d{2}$"]
        if not any(re.match(p, v) for p in patterns):
            raise ValueError(
                "Start date must be in format YYYY, YYYY-MM, or YYYY-MM-DD"
            )
        return v

    @field_validator("end_date")
    @classmethod
    def validate_end_date(cls, v):
        if v is None:
            return v
        patterns = [r"^\d{4}$", r"^\d{4}-\d{2}$", r"^\d{4}-\d{2}-\d{2}$"]
        if not any(re.match(p, v) for p in patterns):
            raise ValueError("End date must be in format YYYY, YYYY-MM, or YYYY-MM-DD")
        return v

    @field_validator("phones")
    @classmethod
    def validate_phones(cls, v):
        # accept any layout and canonicalize to '(XXX) XXX-XXXX'; reject the truly invalid
        normalized = []
        for phone in v:
            if not phone or not phone.strip():
                continue
            canonical = normalize_phone_number(phone)
            if not canonical:
                raise ValueError(f"Invalid phone number: '{phone}'")
            normalized.append(canonical)
        return normalized

    @field_validator("emails")
    @classmethod
    def validate_emails(cls, v):
        for email in v:
            if not is_valid_email(email):
                raise ValueError(
                    f"Email must be in format 'anything@anything', got: '{email}'"
                )
        return v

    @field_validator("urls", "source_urls")
    @classmethod
    def validate_urls(cls, v):
        cleaned = []
        for url in v:
            if not url or not url.strip():
                continue
            if not url.startswith(("http://", "https://")):
                raise ValueError(
                    f"Website must start with 'http://' or 'https://', got: '{url}'"
                )
            if not is_web_url(url):
                raise ValueError(
                    f"Website must be a valid URL with a domain, got: '{url}'"
                )
            cleaned.append(url)
        return cleaned

    @field_validator("source_urls")
    @classmethod
    def validate_source_urls(cls, v):
        for url in v:
            if not url.startswith(("http://", "https://")):
                raise ValueError(
                    f"Source URL must start with 'http://' or 'https://', got: '{url}'"
                )
            if not is_web_url(url):
                raise ValueError(
                    f"Source URL must be a valid URL with a domain, got: '{url}'"
                )
        return v


# An `image` still pointing at the file the scrape downloaded, before anyone resolved it.
LOCAL_IMAGE_PREFIX = "local://"


class ExtractedPersonRecord(BaseModel):
    """One person as a page yielded them, before anyone says where the page was.

    Deliberately holds nothing the extractor could not have read off the page. It is passed
    to the model as a structured-output schema, so a `source_url` here would be an invitation
    to invent a plausible one — provenance comes from whoever genuinely has it.

    One record per label, verbatim. Not decomposed into role + designation: cp.org owns that,
    and splitting here loses which went with which.
    """

    name: str
    label: str
    # The organization as the page writes it over the person, as `label` is the office;
    # `organization_id` is matched from it, so a wrong match can be repaired from the record.
    organization_label: Optional[str] = None

    phone: Optional[str] = None
    email: Optional[str] = None
    url: Optional[str] = None

    start_date: Optional[str] = None
    end_date: Optional[str] = None
    image: Optional[str] = None


class PersonSourceRecord(ExtractedPersonRecord):
    """One source record, stamped with the page it came from.

    The unit that crosses the pipeline/cp.org boundary. Several may describe one person —
    reconciling them is cp.org's job, because that is where the taxonomy, the role priorities
    and the known people live.

    No "LLM" in the name on purpose: the pipeline could swap extraction for a DOM parser and
    the boundary contract should not change, or become a lie.
    """

    source_url: str
    # Stated by the source, as a sheet row does. Not on `ExtractedPersonRecord`: a page names
    # someone once, and asking the extractor for more invites it to invent them.
    other_names: List[str] = []
    # Which body's extraction produced it — known from which prompt ran, not read off the page.
    # None for records that predate bodies: stored `source_records` rows and older artifacts.
    organization_id: str | None = None
    # What chose `organization_id`; None when nothing did (ingest's default) and on older records.
    organization_placed_by: OrganizationPlacedBy | None = None
    # Where we serve the photo. cp.org fills it at ingest from a downloaded `local://` file;
    # a record replayed from an unchanged page downloads nothing and arrives with it set.
    cdn_image: Optional[str] = None


class PublishedSourcePage(BaseModel):
    """A url's latest usable `source_pages` row: what a run may reuse if the page is unchanged."""

    source_url: str
    # The row where the LLM last actually read this page; a reuse points at it.
    read_source_page_id: str
    page_hash: str
    prompt_hash: Optional[str] = None
    is_relevant: Optional[bool] = None
    organization_ids: List[str] = []
    relevant_urls: Optional[List[str]] = None
    known_records: List[PersonSourceRecord] = []


class Post(BaseModel):
    """The `posts` row, plus the label composed on read."""

    id: str
    jurisdiction_ocdid: str
    organization_id: str
    role_id: str
    division_ocdid: str
    label: str
    # What this organization calls the role: `posts.role_label`, which the fold writes.
    role_label: str
    meta_headcount: int = 1


class KnownOrganization(BaseModel):
    """A body cp.org already holds, with its posts — `GET /api/v1/organizations/{ocdid}`.

    "Known" as against what a scrape finds. The nesting is what the org-scoped prompts need:
    this body's posts are the pick list, every other body's the exclusion set.
    """

    id: str
    name: str
    url: str | None = None
    meta_is_default: bool = False
    posts: list[Post] = []
    # What its government form (or, for a county, its state) says it holds; empty if nothing does.
    role_labels: list[str] = []


class Membership(BaseModel):
    """One open membership, as `PERSON_MEMBERSHIPS` projects it. Narrower than the frontend's
    `Membership`, which the posts-list page needs for `decompose`."""

    # memberships
    post_id: str
    organization_id: str = ""
    label: Optional[str] = None
    source_labels: List[str] = []
    # Where the pages that recorded this membership were. The pipeline seeds each body's next
    # crawl from these, which is why they ride the roster rather than a query of their own.
    source_urls: List[str] = []
    start_date: Optional[str] = None
    end_date: Optional[str] = None

    # posts, and roles, through the join
    role_id: str
    division_ocdid: str
    role_label: str

    # composed by `database.people.labelled` — no column holds it
    post_label: str = ""


class DerivedPerson(PersonBase):
    """One person's source records combined — what `people_derivation` produces.

    Not a people row: nothing is written yet, and no post has been derived, so it carries the
    raw `labels` and no membership.
    """

    source_urls: List[str] = []
    updated_at: Optional[str] = None
    # Verbatim, one per office. Decomposition into role + division + unmatched happens later,
    # in `derive_roles`.
    labels: List[str] = []


class Person(PersonBase):
    """The people row and its open memberships.

    `GET /people` returns this model directly, so a key `PERSON_JSON` projects but this does
    not declare is dropped from the response rather than rejected.
    """

    source_urls: List[str] = []
    updated_at: Optional[str] = None
    memberships: List[Membership] = []


class OpenStatesRole(BaseModel):
    # The seat's own name — `derive_post_label(role_label, division_ocdid)`, so "Council
    # Member, District 5" rather than the bare role. Composed at the publish boundary, because
    # it is composed on read everywhere else too and is not a column.
    name: Optional[str] = None
    # The canonical slug ("mayor"). What a consumer matches on; `name` is what they display.
    role_id: Optional[str] = None
    # Carried per role rather than on the person: the role is what belongs to a place, and a
    # self-describing entry survives being read on its own.
    jurisdiction_ocdid: Optional[str] = None
    division_ocdid: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None


class OpenStatesPersonRecord(PersonBase):
    """One person as written to open-data. The keys of `PERSON_JSON`; a key it does not declare
    is dropped from the published file."""

    source_urls: List[str] = []
    updated_at: Optional[str] = None
    # `roles`, not `memberships`: the published file describes what someone *is*, and
    # "membership" is the database's word for the row that records it.
    #
    # `labels`, `label`, `start_date` and `end_date` used to sit at this level too. The first
    # two are per-seat wording that `roles[].role_label` and `roles[].source_labels` already
    # carry; the dates are per-term, and one pair per person could only describe one seat.
    roles: List[OpenStatesRole] = []


class LLMCall(BaseModel):
    """One HTTP call to a gateway.

    **In `shared` so it can be the single declaration of these columns.** `pipelines` writes
    them into `costs.json` and `civicpatch.org` reads them into `llm_calls` (migration 171);
    that reader derives its column list from `model_fields` here, so a field added below reaches
    the table instead of being silently dropped on the way in.

    No timestamp: `llm_calls.created_at` is when the row landed, and a per-call date written
    into `costs.json` had no reader at all.
    """

    # what was asked, and of what
    prompt_name: str
    source_url: str | None = None
    chunk_index: int | None = None
    chunk_count: int | None = None
    # The two retry loops mean different things: `attempt` is the transport retry inside one
    # call, `seed` marks the heuristics pass that re-ran the whole prompt.
    attempt: int = 1
    seed: int | None = None

    # who answered, and by what route
    gateway: str
    model: str
    routed_model: str = ""
    upstream_provider: str = ""
    generation_id: str | None = None

    input_tokens: int
    output_tokens: int
    cached_input_tokens: int = 0
    reasoning_tokens: int = 0

    # What the provider says it charged. None when it states none — the grounded Google calls,
    # which are punted from `llm_calls` entirely. Never derived from a price table: one went
    # stale silently and reported zero spend for an unlisted (model, provider) pair.
    cost_usd: Decimal | None = None
    web_search: bool = False
    duration_ms: int | None = None

    finish_reason: str | None = None
    # Why the response could not be used; None means it was. The call billed either way.
    error: str | None = None


class PipelineRunLimits(BaseModel):
    """The ceilings one pipeline run may not cross.

    Was `JobConfig` — "job" is the vocabulary `pipeline_runs` replaced, and these are limits
    rather than configuration: `PipelineRunConfig` already holds what to scrape.

    `pipeline_run_cap_usd` carries its unit in the name, matching the column it is resolved
    from. It was `pipeline_run_cost_limit` with `# in USD` in a comment, which is a unit nobody
    greps for.
    """

    max_pages: int
    pipeline_run_cap_usd: Decimal


class JurisdictionLevel(StrEnum):
    # Values mirror open-data's data_source/<state>/<level>/ directory names, which are
    # also stored verbatim in jurisdictions.level.
    STATE = "state"
    COUNTIES = "counties"
    LOCAL = "local"


class GovernmentForm(StrEnum):
    MAYOR_COUNCIL = "mayor_council"
    COUNCIL_MANAGER = "council_manager"
    COMMISSION = "commission"
    TOWNSHIP_BOARD = "township_board"
    OPEN_TOWN_MEETING = "open_town_meeting"
    REPRESENTATIVE_TOWN_MEETING = "representative_town_meeting"
    COUNTY_EXECUTIVE = "county_executive"
    # A state's own, not the country's: Vermont's and Michigan's statutory villages.
    VILLAGE_BOARD = "village_board"
    # Oregon's county court, a county judge and commissioners (ORS 203.111).
    COUNTY_COURT = "county_court"
    # Maine's plantations: an annual meeting and 3 elected assessors who are its select board (30-A §§ 7001, 7007).
    PLANTATION = "plantation"


class JurisdictionId(BaseModel):
    country: str
    state: str
    county: Optional[str] = None
    place_label: str = "place"
    # State-level and county-level OCDIDs have no place component.
    place: Optional[str] = None
    jurisdiction_type: str

    @property
    def level(self) -> JurisdictionLevel:
        # A place under a county is still local — the county segment locates it, it does
        # not make it a county. Derived, not stored, so it cannot drift from the parts.
        if self.place:
            return JurisdictionLevel.LOCAL
        if self.county:
            return JurisdictionLevel.COUNTIES
        return JurisdictionLevel.STATE


class JurisdictionEntry(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str
    url: Optional[str] = None
    comments: List[str] = []


class JurisdictionsFile(BaseModel):
    model_config = ConfigDict(extra="allow")

    jurisdictions: List[JurisdictionEntry] = []


class PipelineRunConfig(BaseModel):
    # open-data reads this field from pipeline_run_context.json to detect domain drift
    # and update jurisdictions.yml (scripts/github_actions/update_jurisdiction_url.py)
    url: str
    name: Optional[str] = None
    source_urls: Optional[List[str]] = None
    # What this run may spend, resolved from `state_settings` at dispatch. None inherits
    # `pipeline.yml`'s default, which is what keeps local runs working with no state row.
    #
    # Here rather than threaded as a parameter through five signatures: it is per-run
    # configuration and this model is already the per-run configuration. It also means the run
    # context records the ceiling it ran under, which is the first thing worth knowing when
    # asking why a scrape stopped early.
    pipeline_run_cap_usd: Optional[Decimal] = None
    # Resolved by cp.org when the run starts: the saved form, else what open-data's config
    # files decide. None means nobody has decided yet.
    government_form: Optional[GovernmentForm] = None
    # Kept out of the saved run context: it is a whole jurisdiction's records, and each reused
    # row already names where its verdict came from.
    published_source_pages: List[PublishedSourcePage] = Field(default=[], exclude=True)
    # The posts the jurisdiction's governing law establishes, as cp.org holds them at the start.
    governing_law_posts: List["GoverningLawPost"] = []


class IssueCode(str, Enum):
    ABSENT_PERSON = "absent_person"
    NEW_PERSON = "new_person"
    MOVED_PERSON = "moved_person"
    TOO_FEW_PEOPLE = "too_few_people"
    DUPLICATE_UNIQUE_ROLE = "duplicate_unique_role"
    DIVISION_NUMBERING_GAP = "division_numbering_gap"
    # A scrape that found nobody in one of the jurisdiction's organizations.
    NOBODY_FOUND_IN_ORGANIZATION = "nobody_found_in_organization"
    # A post the scrape names that does not exist yet: approving the scrape creates it.
    NEW_POST = "new_post"
    # A record the general model placed after Jev was unsure: the organization to check.
    UNCERTAIN_ORGANIZATION = "uncertain_organization"
    # A field moved on someone who is in both rosters.
    CHANGED_FIELD = "changed_field"


# Two packages write this anchor and the frontend reads it; a typo un-anchors an issue silently.
POST_FIELD = "post_id"


class Issue(BaseModel):
    code: IssueCode
    message: str
    person_ids: List[str] = []
    field: Optional[str] = None


class RoleStatus(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class RoleAliasStatus(str, Enum):
    ACTIVE = "active"
    # submitted but unapproved — stored, never matched.
    CANDIDATE = "candidate"


class SelectionMethod(StrEnum):
    """How a role is filled. Only an `elected_by_voters` role is a post's role; an
    `elected_by_members` role stays on the membership of the post its holder was elected to."""

    ELECTED_BY_VOTERS = "elected_by_voters"
    ELECTED_BY_MEMBERS = "elected_by_members"
    APPOINTED = "appointed"


class Role(BaseModel):
    # id is a slug ("council-member"), not a uuid — stable identity, immutable
    # through a label rename. label is display only.
    id: str
    label: str
    # not optional: the column is NOT NULL, and `get_role_configs` filters on
    # this, so a None would silently decide whether the role matches.
    status: RoleStatus = RoleStatus.ACTIVE
    is_unique: bool | None = None
    priority: int | None = None
    selection_method: SelectionMethod = SelectionMethod.ELECTED_BY_VOTERS
    aliases: List[str] = []


class RoleConfig(BaseModel):
    roles: List[Role] = []


# `jurisdictions.extras_organizations`: what a jurisdiction's governing law says its government is
# made of, as Open Civic Data Posts, each naming its organization as OCD's `organization_id` does;
# what OCD has no field for sits in `extras`, as OCD allows. Flat, since every reader looks up by role.


class QuoteScope(StrEnum):
    """How much text around the model's quote it took to name the role and the method: the
    narrower, the more directly the quote supports the post."""

    SENTENCE = "sentence"
    SECTION_BODY = "section_body"
    SECTION = "section"


class SourceExtras(BaseModel):
    # The law version the quote was checked against.
    law_version_id: str
    matched_in: QuoteScope


class Source(BaseModel):
    url: str
    # The quote, word for word from the cached text.
    note: str
    extras: SourceExtras


class GoverningLawPostExtras(BaseModel):
    # None: the law establishes the post but the run found no clause saying how it is filled,
    # so the role's default applies.
    selection_method: SelectionMethod | None = None


class GoverningLawPost(BaseModel):
    # A role id from config ("member"); OCD's is free text.
    role: str
    # The office's name as the law writes it ("Selectboard member", "Mayor-President"): what
    # readers see for this role in this organization, through `organizations.role_labels`.
    label: str
    # The organization's name as config derives it ("Council"), until organizations have ids
    # of their own; the same stand-in `role` makes for OCD's free text.
    organization_id: str
    # None when the law states no number.
    maximum_memberships: int | None = Field(default=None, ge=1)
    # A post exists here only because the law was quoted for it.
    sources: List[Source] = Field(min_length=1)
    extras: GoverningLawPostExtras = GoverningLawPostExtras()


class GoverningLawOrganizationsExtras(BaseModel):
    # The newest `first_seen_at` of the law versions these were read from: a newer version means read again.
    newest_law_version_seen_at: datetime
    # Everything the answer was read from, hashed: a run with the same hash copies these posts.
    # None on answers written before it existed, which are never copied.
    input_hash: str | None = None


class GoverningLawOrganizations(BaseModel):
    posts: List[GoverningLawPost]
    extras: GoverningLawOrganizationsExtras

    def selection_methods(self) -> dict[str, SelectionMethod]:
        """Role id -> how this jurisdiction's law fills it, for the posts whose clause was found."""
        return {post.role: post.extras.selection_method for post in self.posts if post.extras.selection_method is not None}


class PersonFormSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    user_id: str


class RunFormSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    pipeline_run_id: str
    # The law's clause that settles the form, checked as a post's quote is.
    quote: Source


# `jurisdictions.extras_government_form_source`: who set the form. A run never replaces a person's.
GovernmentFormSource = PersonFormSource | RunFormSource


class LawKind(StrEnum):
    """Set by where a row came from, never by reading the text."""

    # A state's constitution, on the state jurisdiction.
    CONSTITUTION = "constitution"
    # A state's statutes, on the state jurisdiction.
    STATUTE = "statute"
    # The place's own charter, passed by the legislature or adopted by its voters.
    CHARTER = "charter"
    # A code library: where to look, and it may hold the charter.
    CODE = "code"
    # A plan from the state's menu adopted by vote: New Jersey's Faulkner Act, Pennsylvania's optional plans.
    OPTIONAL_PLAN = "optional_plan"
    # The place's ballot measures: an elected mayor where the general law lets the council choose.
    BALLOT_MEASURE = "ballot_measure"


class LawVersion(BaseModel):
    """A `law_versions` row, as the API answers it: the text is fetched by id. Its kind is its law's."""

    id: str
    law_id: str
    kind: LawKind
    source_url: str
    text_blob_id: str
    # None for a version stored before law versions kept their file.
    file_blob_id: str | None
    first_seen_at: datetime
    last_checked_at: datetime
    pipeline_run_id: str | None
    uploaded_by_user_id: str | None
    # Contract: its law's mark, set only on a part from a statute's zip manifest.
    form_of_government: bool | None


class Law(BaseModel):
    """One row of the `laws` table: a law's table of contents, as a person or a run cites it."""

    kind: LawKind
    url: str = Field(min_length=1)
    name: str | None = Field(default=None, min_length=1)
    citation: str | None = Field(default=None, min_length=1)
    # The page that cited the law, when it isn't the law's own.
    source_url: str | None = None

    @field_validator("url", "source_url")
    @classmethod
    def validate_links(cls, url: str | None) -> str | None:
        return refuse_non_web_url(url)


class SavedLaw(Law):
    """A law as stored: its id names it to remove; exactly one of the person and the run is its source."""

    id: str
    jurisdiction_ocdid: str
    added_by_user_id: str | None = None
    pipeline_run_id: str | None = None
    part_of_law_id: str | None = None
    # A part's place in its law's table of contents, from 1; none on a whole law or a part no longer listed.
    sort_order: int | None = Field(default=None, ge=1)
    # Contract: set only on a part from a statute's zip manifest (shared.utils.law_zip).
    form_of_government: bool | None = None

    def law(self) -> Law:
        return Law.model_validate(self.model_dump(include=set(Law.model_fields)))


class LawPartLink(BaseModel):
    """A part as its law's table of contents lists it: its link, and the link's text when it has any."""

    url: str = Field(min_length=1)
    name: str | None = Field(default=None, min_length=1)
    # Contract: set only from a statute's zip manifest (shared.utils.law_zip); a crawled part has none.
    form_of_government: bool | None = None

    @field_validator("url")
    @classmethod
    def validate_link(cls, url: str) -> str | None:
        return refuse_non_web_url(url)


class LawDocument(BaseModel):
    """A place's document a run reads for a law: its whole text, or a copy of its url's page."""

    model_config = ConfigDict(frozen=True)

    id: str
    created_at: datetime


class DocumentFile(BaseModel):
    """A document's file as stored, read back for the run."""

    body: bytes
    content_type: str


class CollectedLaw(SavedLaw):
    """A law as a pipeline 1 run is told it. Its text stands for the whole law, read in place of the web; else a copy
    of its url is read in place of fetching that page, and its parts are found as from the web."""

    text: LawDocument | None
    url_copy: LawDocument | None


class JurisdictionExtras(BaseModel):
    """`PATCH /api/v1/jurisdictions/{ocdid}`: cp.org's own fields on a jurisdiction. A field left
    out stays as it is; a field sent replaces what was there, and may not be null."""

    model_config = ConfigDict(extra="forbid")

    extras_government_form: GovernmentForm | None = None
    # A run sends its own with the form; a person's is recorded by the route, whatever the body says.
    extras_government_form_source: RunFormSource | None = None
    extras_organizations: GoverningLawOrganizations | None = None

    @model_validator(mode="after")
    def _sent_fields_have_values(self) -> "JurisdictionExtras":
        if not self.model_fields_set:
            raise ValueError("send at least one field")
        nulls = sorted(field for field in self.model_fields_set if getattr(self, field) is None)
        if nulls:
            raise ValueError(f"leave a field out to keep it, rather than sending null: {', '.join(nulls)}")
        if self.extras_government_form_source is not None and self.extras_government_form is None:
            raise ValueError("a government form's source is sent with the form it is the source of")
        return self
