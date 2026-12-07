from datetime import UTC, datetime, timedelta

import pytest

from core.activity_feed import KIND_BY_TYPE, activity_types_for, changed_fields, fold_lines, includes_runs, name_with_state
from schemas.activity import (
    ActivityEntry,
    ActivityKind,
    ActivityLineKey,
    ActivityLinePage,
    ActivityLineSource,
    RunEntry,
)
from shared.utils.statuses import ActivityType, PipelineRunKind

pytestmark = pytest.mark.unit

OCDID = "ocd-jurisdiction/country:us/state:vt/place:georgia/government"
CHANGESET = "changeset-1"
T0 = datetime(2026, 12, 2, 17, 0, tzinfo=UTC)
LABELS = {"emails": "Email", "end_date": "Term end"}


def _entry(
    entry_id: str,
    activity_type: ActivityType,
    minutes: int,
    changeset_id: str | None = None,
    changes: dict | None = None,
) -> ActivityEntry:
    return ActivityEntry(
        id=entry_id,
        type=activity_type,
        jurisdiction_ocdid=OCDID,
        jurisdiction_name="Georgia town",
        jurisdiction_path=OCDID,
        changeset_id=changeset_id,
        changes=changes,
        author_name="michelle",
        author_role="admins",
        is_system=False,
        created_at=T0 + timedelta(minutes=minutes),
        summary=f"summary of {entry_id}",
    )


def _run(
    run_id: str, status: str, changeset_id: str | None = None, finished_at: datetime | None = T0 - timedelta(minutes=20)
) -> RunEntry:
    return RunEntry(
        id=run_id,
        kind=PipelineRunKind.PEOPLE_COLLECTOR,
        status=status,
        jurisdiction_ocdid=OCDID,
        jurisdiction_name="Georgia town",
        changeset_id=changeset_id,
        author_name="system",
        author_role="admins",
        is_system=True,
        created_at=T0 - timedelta(minutes=30),
        finished_at=finished_at,
    )


def _key(line_id: str, source: ActivityLineSource) -> ActivityLineKey:
    return ActivityLineKey(line_id=line_id, source=source, last_at=T0)


# ── Kinds ─────────────────────────────────────────────────────────────────


def test_every_activity_type_has_a_kind():
    assert set(KIND_BY_TYPE) == set(ActivityType)


def test_kinds_never_ask_for_run_start_or_end_rows():
    types = activity_types_for(list(ActivityKind))

    assert ActivityType.PIPELINE_RUN_START not in types
    assert ActivityType.PIPELINE_RUN_END not in types
    assert ActivityType.PUBLISH_REVIEW in types


def test_only_scrapes_include_runs():
    assert includes_runs([ActivityKind.SCRAPES]) is True
    assert includes_runs([ActivityKind.EDITS, ActivityKind.PUBLISHES]) is False


# ── Folding lines ─────────────────────────────────────────────────────────


def test_a_run_is_one_scrape_line_from_start_to_finish():
    run = _run("run-1", "SUCCESS")
    page = ActivityLinePage(total=1, keys=[_key("run-1", ActivityLineSource.RUN)], entries=[], runs=[run])

    [line] = fold_lines(page, LABELS)

    assert line.kind == ActivityKind.SCRAPES
    assert line.summary == "People scrape."
    assert (line.started_at, line.ended_at) == (run.created_at, run.finished_at)


def test_a_failed_run_says_so():
    page = ActivityLinePage(total=1, keys=[_key("run-1", ActivityLineSource.RUN)], entries=[], runs=[_run("run-1", "ERROR")])

    assert fold_lines(page, LABELS)[0].summary == "People scrape failed."


def test_a_running_run_says_it_started():
    run = _run("run-1", "FETCH_PAGES", finished_at=None)
    page = ActivityLinePage(total=1, keys=[_key("run-1", ActivityLineSource.RUN)], entries=[], runs=[run])

    assert fold_lines(page, LABELS)[0].summary == "People scrape started."


def test_a_publish_of_a_scraped_changeset_folds_its_rows_and_names_its_run():
    entries = [
        _entry("a", ActivityType.ADD_PERSON, 0, CHANGESET),
        _entry("b", ActivityType.ADD_PERSON, 0, CHANGESET),
        _entry("c", ActivityType.ADD_POST, 0, CHANGESET),
        _entry("p", ActivityType.PUBLISH_REVIEW, 1, CHANGESET),
    ]
    source_run = _run("run-1", "SUCCESS", changeset_id=CHANGESET)
    page = ActivityLinePage(
        total=1, keys=[_key(CHANGESET, ActivityLineSource.ACTIVITY)], entries=entries, runs=[source_run]
    )

    [line] = fold_lines(page, LABELS)

    assert line.kind == ActivityKind.PUBLISHES
    assert line.summary == "summary of p, 2 people added, 1 post added"
    assert [entry.id for entry in line.entries] == ["a", "b", "c"]
    assert line.from_run_at == source_run.created_at


def test_a_publish_of_a_hand_edit_names_no_run():
    entries = [
        _entry("e", ActivityType.EDIT_PERSON, 0, CHANGESET),
        _entry("p", ActivityType.PUBLISH_REVIEW, 1, CHANGESET),
    ]
    page = ActivityLinePage(total=1, keys=[_key(CHANGESET, ActivityLineSource.ACTIVITY)], entries=entries, runs=[])

    [line] = fold_lines(page, LABELS)

    assert line.summary == "summary of p, 1 person edited"
    assert line.from_run_at is None


def test_a_lone_edit_is_its_own_line_with_nothing_to_fold():
    page = ActivityLinePage(
        total=1,
        keys=[_key("lone", ActivityLineSource.ACTIVITY)],
        entries=[_entry("lone", ActivityType.EDIT_JURISDICTION, 0)],
        runs=[],
    )

    [line] = fold_lines(page, LABELS)

    assert (line.kind, line.summary, line.entries) == (ActivityKind.EDITS, "summary of lone", [])


def test_lines_keep_the_page_order_and_drop_a_key_with_no_rows():
    page = ActivityLinePage(
        total=3,
        keys=[
            _key("lone", ActivityLineSource.ACTIVITY),
            _key("gone", ActivityLineSource.ACTIVITY),
            _key("run-1", ActivityLineSource.RUN),
        ],
        entries=[_entry("lone", ActivityType.EDIT_PERSON, 0)],
        runs=[_run("run-1", "SUCCESS")],
    )

    assert [line.id for line in fold_lines(page, LABELS)] == ["lone", "run-1"]


def test_a_jurisdiction_is_named_with_its_state():
    assert name_with_state("Georgia town", OCDID) == "Georgia town, Vermont"


def test_a_state_is_not_named_twice():
    assert name_with_state("Vermont", "ocd-jurisdiction/country:us/state:vt/government") == "Vermont"


def test_a_line_with_no_jurisdiction_has_no_name():
    assert name_with_state(None, None) is None


def test_a_line_names_its_jurisdiction_with_its_state():
    page = ActivityLinePage(total=1, keys=[_key("run-1", ActivityLineSource.RUN)], entries=[], runs=[_run("run-1", "SUCCESS")])

    assert fold_lines(page, LABELS)[0].jurisdiction_name == "Georgia town, Vermont"


def test_changed_fields_use_the_editors_labels_and_keep_an_unlabelled_key():
    entry = _entry("e", ActivityType.EDIT_PERSON, 0, changes={"fields": [{"field": "emails"}, {"field": "end_date"}, {"field": "label"}]})

    assert changed_fields(entry, LABELS) == ["email", "term end", "label"]


def test_a_folded_row_carries_its_changed_fields():
    entries = [
        _entry("e", ActivityType.EDIT_PERSON, 0, CHANGESET, changes={"fields": [{"field": "emails"}]}),
        _entry("p", ActivityType.PUBLISH_REVIEW, 1, CHANGESET),
    ]
    page = ActivityLinePage(total=1, keys=[_key(CHANGESET, ActivityLineSource.ACTIVITY)], entries=entries, runs=[])

    [line] = fold_lines(page, LABELS)

    assert [entry.changed_fields for entry in line.entries] == [["email"]]
