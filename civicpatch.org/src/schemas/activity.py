from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel
from schemas.claims import EntityType
from shared.utils.statuses import ActivityType, PipelineRunKind


class FieldChange(BaseModel):
    field: str
    before: Any | None = None
    after: Any | None = None
    # Why somebody said so — "phoned the clerk, there really are five trustees". Only an
    # claim carries one, and this is the single place it is recorded: `claims` is
    # current state and gets overwritten, so the log is what keeps a superseded justification.
    sources: list[dict] = []


# The seat a membership points at, named once: written in `database.memberships` and read back
# in `core.activity` to tell a move from a first assignment.
MEMBERSHIP_POST_FIELD = "post_id"


class Change(BaseModel):
    entity_type: EntityType
    entity_id: str
    subject: str
    detail: str | None = None
    fields: list[FieldChange] = []


class PersonChange(BaseModel):
    """A typed change `people_diff` produces: which kind of event, and what it says."""

    type: ActivityType
    payload: Change


class RosterChange(BaseModel):
    """One roster change under a changeset's timeline entry.

    `name` is what the change is about, `fields` is what moved. The per-type payloads name that
    subject differently — `person_name` on person and membership events, `label` (falling back
    to `role_id`) on post ones — and resolving it here is what lets a reader treat every change
    alike.

    A membership move is a `post` field change like any other, rather than its own key: the
    verb is already in `type`, so a second signal for it only invites the two to disagree.

    `detail` is the seat a membership names. Without it the only renderable thing left for an
    assignment is the field name `post_id` or a raw uuid, because a membership's subject is the
    person and the post's label would otherwise be dropped on the way out.
    """

    type: ActivityType
    created_at: datetime
    name: str
    detail: str | None = None
    fields: list[FieldChange] = []


class ActivityEntry(BaseModel):
    id: str
    type: ActivityType
    jurisdiction_ocdid: str | None
    jurisdiction_name: str | None
    jurisdiction_path: str | None = None
    changeset_id: str | None
    pull_request_url: str | None = None
    # Raw JSONB payload — shape varies by type. Kept as a dict so the wire
    # contract doesn't break when new types are added; humans read `summary`,
    # specialized renderers (e.g. person field-diff expander) can still dig in.
    changes: dict[str, Any] | None
    author_name: str | None
    author_role: str | None
    # True when the actor is the seeded system account (database.users.SYSTEM_USER_ID)
    # rather than a person — computed from the user id, not the display name, since a
    # username is editable and a string match on it would silently stop working.
    is_system: bool
    created_at: datetime
    summary: str
    # The editor's labels for the fields it changed, filled in by `core.activity_feed`.
    changed_fields: list[str] = []


class ActivityWho(StrEnum):
    """Whose activity the feed shows. Quarantined is default-role people, reviewed for spam."""

    EVERYONE = "everyone"
    PEOPLE = "people"
    SYSTEM = "system"
    QUARANTINED = "quarantined"


class ActivityKind(StrEnum):
    """The feed's kind filter: every `ActivityType` belongs to one (`core.activity_feed`), and a
    pipeline run is a scrape."""

    PUBLISHES = "publishes"
    EDITS = "edits"
    SCRAPES = "scrapes"
    POSTS = "posts"
    CONFIG = "config"
    IMPORTS = "imports"


class ActivityLineSource(StrEnum):
    ACTIVITY = "activity"
    RUN = "run"


class RunEntry(BaseModel):
    """A `pipeline_runs` row as the feed shows it: one scrape, start to finish."""

    id: str
    kind: PipelineRunKind
    # A run's current step while it runs, so not only `PipelineRunStatus`.
    status: str | None
    jurisdiction_ocdid: str
    jurisdiction_name: str | None
    changeset_id: str | None
    author_name: str | None
    author_role: str | None
    is_system: bool
    created_at: datetime
    finished_at: datetime | None


class ActivityLineKey(BaseModel):
    """One feed line on a page: a run's id, or a changeset id, or a lone activity row's id."""

    line_id: str
    source: ActivityLineSource
    last_at: datetime


class ActivityLinePage(BaseModel):
    """One page of lines and everything they are made of, before `core.activity_feed` folds them.
    `runs` also holds the run that proposed a published changeset, so a publish can name it."""

    total: int
    keys: list[ActivityLineKey]
    entries: list[ActivityEntry]
    runs: list[RunEntry]


class ActivityLine(BaseModel):
    """One line of the feed, as the page shows it: a run, a changeset's rows, or a lone row.
    `entries` are the rows a publish folds; `from_run_at` names the run a published changeset came
    from."""

    id: str
    kind: ActivityKind
    summary: str
    jurisdiction_ocdid: str | None
    # With its state ("Oregon City city, Oregon"), unlike an entry's.
    jurisdiction_name: str | None
    jurisdiction_path: str | None
    author_name: str | None
    author_role: str | None
    is_system: bool
    started_at: datetime
    ended_at: datetime | None
    pull_request_url: str | None = None
    from_run_at: datetime | None = None
    entries: list[ActivityEntry] = []


class ActivityFeedLinks(BaseModel):
    """The URLs in the Atom feed."""

    instance_url: str
    feed_url: str
    page_url: str
    stylesheet_urls: list[str]


class ActivityLineCounts(BaseModel):
    """What each rail pick would show: each who under the kinds picked, each kind under the who."""

    who: dict[ActivityWho, int]
    kinds: dict[ActivityKind, int]


class PublicPublication(BaseModel):
    """A publish event, stripped to what an anonymous visitor may see: which jurisdiction
    changed, not who changed it, no internal review detail. `commit_url` is a link to the
    open-data commit, already public."""

    jurisdiction_ocdid: str
    jurisdiction_name: str | None
    state: str | None
    commit_url: str | None
    kind: str | None
    created_at: datetime
    review_count: int


class ChangedJurisdiction(BaseModel):
    """One jurisdiction the feed says changed, what kinds of change reached it, and which
    changesets they belonged to.

    The types are carried so the open-data commit can name what it is mirroring — a sweep knows
    the jurisdiction changed but, without them, nothing about how.

    `changeset_ids` is what lets the sweep stamp `change_url`, which `promote_to_reviewed` used
    to do by holding the id itself. Plural because one commit legitimately covers several
    changesets' worth of change — the one-id-per-commit shape could not say that.
    """

    jurisdiction_ocdid: str
    change_types: list[str]
    changeset_ids: list[str] = []
