"""The activity feed's lines, pure: which activity types each kind filter means, and how a page of
`database.activity_lines` rows folds into the lines the page shows."""

from collections import Counter
from collections.abc import Iterable

from schemas.activity import (
    ActivityEntry,
    ActivityKind,
    ActivityLine,
    ActivityLinePage,
    ActivityLineKey,
    ActivityLineSource,
    FieldChange,
    RunEntry,
)
from shared.schemas import JurisdictionLevel
from shared.utils.id_utils import parse_jurisdiction_ocdid, state_name
from shared.utils.statuses import ActivityType, PipelineRunKind, PipelineRunStatus

# Every type belongs to one kind; a run's start and end are scrapes, shown by the run's own line.
KIND_BY_TYPE: dict[ActivityType, ActivityKind] = {
    ActivityType.PUBLISH_REVIEW: ActivityKind.PUBLISHES,
    ActivityType.DISMISS_REVIEW: ActivityKind.PUBLISHES,
    ActivityType.ADD_PERSON: ActivityKind.EDITS,
    ActivityType.EDIT_PERSON: ActivityKind.EDITS,
    ActivityType.DELETE_PERSON: ActivityKind.EDITS,
    ActivityType.ASSIGN_MEMBERSHIP: ActivityKind.EDITS,
    ActivityType.ASSERT_FIELD: ActivityKind.EDITS,
    ActivityType.EDIT_JURISDICTION: ActivityKind.EDITS,
    ActivityType.ADD_POST: ActivityKind.POSTS,
    ActivityType.EDIT_POST: ActivityKind.POSTS,
    ActivityType.DELETE_POST: ActivityKind.POSTS,
    ActivityType.ADD_ROLE: ActivityKind.CONFIG,
    ActivityType.EDIT_ROLE: ActivityKind.CONFIG,
    ActivityType.DELETE_ROLE: ActivityKind.CONFIG,
    ActivityType.REORDER_ROLES: ActivityKind.CONFIG,
    ActivityType.SYNC_JURISDICTION_CONFIG: ActivityKind.CONFIG,
    ActivityType.SHEET_IMPORT: ActivityKind.IMPORTS,
    ActivityType.PIPELINE_RUN_START: ActivityKind.SCRAPES,
    ActivityType.PIPELINE_RUN_END: ActivityKind.SCRAPES,
}

RUN_ACTIVITY_TYPES = frozenset({ActivityType.PIPELINE_RUN_START, ActivityType.PIPELINE_RUN_END})

# The row a changeset's line is named after, when it has one.
_CLOSING_TYPES = (ActivityType.PUBLISH_REVIEW, ActivityType.DISMISS_REVIEW)

_PIPELINE_NAMES: dict[PipelineRunKind, str] = {
    PipelineRunKind.GOVERNING_LAW_COLLECTOR: "Governing law",
    PipelineRunKind.ORGANIZATIONS_COLLECTOR: "Organizations",
    PipelineRunKind.PEOPLE_COLLECTOR: "People",
}

# How a folded row is counted under its publish: (one, many).
_COUNT_WORDS: dict[ActivityType, tuple[str, str]] = {
    ActivityType.ADD_PERSON: ("person added", "people added"),
    ActivityType.EDIT_PERSON: ("person edited", "people edited"),
    ActivityType.DELETE_PERSON: ("person deleted", "people deleted"),
    ActivityType.ASSIGN_MEMBERSHIP: ("membership assigned", "memberships assigned"),
    ActivityType.ASSERT_FIELD: ("field asserted", "fields asserted"),
    ActivityType.EDIT_JURISDICTION: ("jurisdiction edit", "jurisdiction edits"),
    ActivityType.ADD_POST: ("post added", "posts added"),
    ActivityType.EDIT_POST: ("post edited", "posts edited"),
    ActivityType.DELETE_POST: ("post deleted", "posts deleted"),
}


def activity_types_for(kinds: Iterable[ActivityKind]) -> list[ActivityType]:
    """The activity rows these kinds ask for. Never the run start and end: a run is its own line."""
    wanted = set(kinds)
    return [
        activity_type
        for activity_type, kind in KIND_BY_TYPE.items()
        if kind in wanted and activity_type not in RUN_ACTIVITY_TYPES
    ]


def includes_runs(kinds: Iterable[ActivityKind]) -> bool:
    return ActivityKind.SCRAPES in set(kinds)


def _counts(entries: list[ActivityEntry]) -> str:
    counted = Counter(entry.type for entry in entries if entry.type in _COUNT_WORDS)
    return ", ".join(
        f"{count} {_COUNT_WORDS[activity_type][0 if count == 1 else 1]}"
        for activity_type, count in counted.items()
    )


def _run_summary(run: RunEntry) -> str:
    name = _PIPELINE_NAMES[run.kind]
    if run.finished_at is None:
        return f"{name} scrape started."
    if run.status != PipelineRunStatus.SUCCESS:
        return f"{name} scrape failed."
    return f"{name} scrape."


def name_with_state(jurisdiction_name: str | None, jurisdiction_ocdid: str | None) -> str | None:
    """The name with its state, unless it is the state."""
    if not jurisdiction_name or not jurisdiction_ocdid:
        return jurisdiction_name
    if parse_jurisdiction_ocdid(jurisdiction_ocdid).level == JurisdictionLevel.STATE:
        return jurisdiction_name
    return f"{jurisdiction_name}, {state_name(jurisdiction_ocdid)}"


def changed_fields(entry: ActivityEntry, field_labels: dict[str, str]) -> list[str]:
    """The fields an entry changed, by the editor's labels; a field the editor doesn't show keeps its key."""
    if entry.changes is None:
        return []
    fields = [FieldChange(**field) for field in entry.changes.get("fields") or []]
    return [field_labels.get(field.field, field.field).lower() for field in fields]


def _run_line(run: RunEntry) -> ActivityLine:
    summary = _run_summary(run)
    return ActivityLine(
        id=run.id,
        kind=ActivityKind.SCRAPES,
        summary=summary,
        jurisdiction_ocdid=run.jurisdiction_ocdid,
        jurisdiction_name=name_with_state(run.jurisdiction_name, run.jurisdiction_ocdid),
        jurisdiction_path=run.jurisdiction_ocdid,
        author_name=run.author_name,
        author_role=run.author_role,
        is_system=run.is_system,
        started_at=run.created_at,
        ended_at=run.finished_at,
    )


def _entries_line(
    line_id: str, entries: list[ActivityEntry], source_run: RunEntry | None, field_labels: dict[str, str]
) -> ActivityLine:
    closing = next((entry for entry in entries if entry.type in _CLOSING_TYPES), None)
    lead = closing or entries[0]
    rest = [entry for entry in entries if entry is not closing]
    if len(entries) == 1:
        summary = lead.summary
    elif closing:
        summary = ", ".join(part for part in (closing.summary, _counts(rest)) if part)
    else:
        summary = _counts(entries) or lead.summary
    return ActivityLine(
        id=line_id,
        kind=KIND_BY_TYPE[lead.type],
        summary=summary,
        jurisdiction_ocdid=lead.jurisdiction_ocdid,
        jurisdiction_name=name_with_state(lead.jurisdiction_name, lead.jurisdiction_ocdid),
        jurisdiction_path=lead.jurisdiction_path,
        author_name=lead.author_name,
        author_role=lead.author_role,
        is_system=lead.is_system,
        started_at=min(entry.created_at for entry in entries),
        ended_at=max(entry.created_at for entry in entries),
        pull_request_url=lead.pull_request_url,
        from_run_at=source_run.created_at if source_run else None,
        entries=[_labelled(entry, field_labels) for entry in rest] if len(entries) > 1 else [],
    )


def _labelled(entry: ActivityEntry, field_labels: dict[str, str]) -> ActivityEntry:
    return entry.model_copy(update={"changed_fields": changed_fields(entry, field_labels)})


def _line(key: ActivityLineKey, page: ActivityLinePage, field_labels: dict[str, str]) -> ActivityLine | None:
    if key.source == ActivityLineSource.RUN:
        run = next((run for run in page.runs if run.id == key.line_id), None)
        return _run_line(run) if run else None
    entries = [entry for entry in page.entries if (entry.changeset_id or entry.id) == key.line_id]
    if not entries:
        return None
    source_run = next((run for run in page.runs if run.changeset_id == key.line_id), None)
    return _entries_line(key.line_id, entries, source_run, field_labels)


def fold_lines(page: ActivityLinePage, field_labels: dict[str, str]) -> list[ActivityLine]:
    """The page's lines in its order. A key whose rows vanished between the two reads is dropped."""
    lines = [_line(key, page, field_labels) for key in page.keys]
    return [line for line in lines if line is not None]
