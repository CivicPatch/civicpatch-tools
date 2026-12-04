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
    RunEntry,
)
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
    PipelineRunKind.GOVERNING_LAW_COLLECTOR: "pipeline 1: governing law",
    PipelineRunKind.ORGANIZATIONS_COLLECTOR: "pipeline 2: organizations",
    PipelineRunKind.PEOPLE_COLLECTOR: "pipeline 3: people",
}

_PIPELINE_PURPOSES: dict[PipelineRunKind, str] = {
    PipelineRunKind.GOVERNING_LAW_COLLECTOR: "Finds the law that governs the place.",
    PipelineRunKind.ORGANIZATIONS_COLLECTOR: "Reads the posts that law sets up.",
    PipelineRunKind.PEOPLE_COLLECTOR: "Finds who holds each post.",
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
        return f"Started {name}. {_PIPELINE_PURPOSES[run.kind]}"
    if run.status != PipelineRunStatus.SUCCESS:
        return f"Ran {name}. Failed."
    return f"Ran {name}. {_PIPELINE_PURPOSES[run.kind]}"


def _run_line(run: RunEntry) -> ActivityLine:
    summary = _run_summary(run)
    return ActivityLine(
        id=run.id,
        kind=ActivityKind.SCRAPES,
        summary=summary,
        jurisdiction_ocdid=run.jurisdiction_ocdid,
        jurisdiction_name=run.jurisdiction_name,
        jurisdiction_path=run.jurisdiction_ocdid,
        author_name=run.author_name,
        author_role=run.author_role,
        is_system=run.is_system,
        started_at=run.created_at,
        ended_at=run.finished_at,
    )


def _entries_line(line_id: str, entries: list[ActivityEntry], source_run: RunEntry | None) -> ActivityLine:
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
        jurisdiction_name=lead.jurisdiction_name,
        jurisdiction_path=lead.jurisdiction_path,
        author_name=lead.author_name,
        author_role=lead.author_role,
        is_system=lead.is_system,
        started_at=min(entry.created_at for entry in entries),
        ended_at=max(entry.created_at for entry in entries),
        pull_request_url=lead.pull_request_url,
        from_run_at=source_run.created_at if source_run else None,
        entries=rest if len(entries) > 1 else [],
    )


def _line(key: ActivityLineKey, page: ActivityLinePage) -> ActivityLine | None:
    if key.source == ActivityLineSource.RUN:
        run = next((run for run in page.runs if run.id == key.line_id), None)
        return _run_line(run) if run else None
    entries = [entry for entry in page.entries if (entry.changeset_id or entry.id) == key.line_id]
    if not entries:
        return None
    source_run = next((run for run in page.runs if run.changeset_id == key.line_id), None)
    return _entries_line(key.line_id, entries, source_run)


def fold_lines(page: ActivityLinePage) -> list[ActivityLine]:
    """The page's lines in its order. A key whose rows vanished between the two reads is dropped."""
    lines = [_line(key, page) for key in page.keys]
    return [line for line in lines if line is not None]
