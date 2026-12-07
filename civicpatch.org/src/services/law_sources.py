"""A jurisdiction's law sources, changed one row at a time or saved a list at a time; each call is one transaction,
and each changed row one activity row."""

import database.jurisdictions as jurisdictions_db
import database.law_sources as law_sources_db
from database.activity import record_change
from database.database import get_pool
from psycopg import AsyncCursor
from schemas.activity import Change, FieldChange
from schemas.claims import EntityType
from core.law_source_lists import placed, refusal_message, save_plan
from schemas.law_source_lists import ChangedLawSource, EntryProblem, LawSourceList, SavedList, SavedListSummary
from schemas.law_sources import LawSourceChange, SavedLawSource
from shared.schemas import JurisdictionLevel, LawSource
from shared.utils.list_matching import Jurisdiction
from shared.utils.statuses import ActivityType

LAW_SOURCE_FIELD = "law_source"
LIST_LEVELS = (JurisdictionLevel.LOCAL, JurisdictionLevel.COUNTIES)
DuplicateLawSource = law_sources_db.DuplicateLawSource


class UnknownJurisdiction(Exception):
    pass


class UnknownLawSource(Exception):
    pass


class ListRefused(ValueError):
    """Entries with no single jurisdiction in the list's state: nothing is saved until they are settled."""

    def __init__(self, state: str, problems: list[EntryProblem]):
        self.problems = problems
        super().__init__(refusal_message(state, problems))


async def get_law_sources(jurisdiction_ocdid: str) -> list[SavedLawSource]:
    return await law_sources_db.get_law_sources(jurisdiction_ocdid)


async def add_law_source(jurisdiction_ocdid: str, change: LawSourceChange, user_id: str) -> SavedLawSource:
    """A person's row: `user_id` is its source. A list's rows come only through `save_law_source_list`."""
    name = await _jurisdiction_name(jurisdiction_ocdid)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        law_source = LawSource(kind=change.kind, url=change.url)
        saved = await law_sources_db.insert_law_source(cur, jurisdiction_ocdid, law_source, user_id)
        await _record(cur, jurisdiction_ocdid, name, None, saved, user_id)
    return saved


async def update_law_source(jurisdiction_ocdid: str, law_source_id: str, change: LawSourceChange, user_id: str) -> SavedLawSource:
    """The row's kind and url become `change`'s and its source stays; sending what is already there logs nothing."""
    name = await _jurisdiction_name(jurisdiction_ocdid)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        before = await _law_source(cur, jurisdiction_ocdid, law_source_id)
        if (before.kind, before.url) == (change.kind, change.url):
            return before
        law_source = before.law_source().model_copy(update={"kind": change.kind, "url": change.url})
        after = await law_sources_db.update_law_source(cur, before, law_source)
        await _record(cur, jurisdiction_ocdid, name, before, after, user_id)
    return after


async def remove_law_source(jurisdiction_ocdid: str, law_source_id: str, user_id: str) -> None:
    name = await _jurisdiction_name(jurisdiction_ocdid)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        before = await _law_source(cur, jurisdiction_ocdid, law_source_id)
        await law_sources_db.delete_law_source(cur, jurisdiction_ocdid, law_source_id)
        await _record(cur, jurisdiction_ocdid, name, before, None, user_id)


async def get_law_source_lists(state: str) -> list[SavedListSummary]:
    return await law_sources_db.get_state_law_source_lists(state)


async def save_law_source_list(law_source_list: LawSourceList, user_id: str) -> SavedList:
    """Rows of other lists and people's rows are never changed."""
    jurisdictions = await _state_jurisdictions(law_source_list)
    result = placed(law_source_list.entries, jurisdictions)
    if result.problems:
        raise ListRefused(law_source_list.state, result.problems)
    names = {jurisdiction.id: jurisdiction.name for jurisdiction in jurisdictions}
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        existing = await law_sources_db.get_places_and_list_law_sources(cur, list(result.entries), law_source_list.listed_by_url)
        plan = save_plan(law_source_list, result.entries, existing)
        added = []
        for ocdid, law_source in plan.added:
            saved = await law_sources_db.insert_law_source(cur, ocdid, law_source, None)
            await _record(cur, ocdid, names[ocdid], None, saved, user_id)
            added.append(saved)
        changed = []
        for before, law_source in plan.changed:
            after = await law_sources_db.update_law_source(cur, before, law_source)
            await _record(cur, before.jurisdiction_ocdid, names[before.jurisdiction_ocdid], before, after, user_id)
            changed.append(ChangedLawSource(before=before, after=after))
    return SavedList(
        added=added,
        changed=changed,
        unchanged_count=len(plan.unchanged),
        already_present=plan.already_present,
        no_longer_listed=plan.no_longer_listed,
    )


async def _state_jurisdictions(law_source_list: LawSourceList) -> list[Jurisdiction]:
    levels = (law_source_list.level,) if law_source_list.level else LIST_LEVELS
    jurisdictions = []
    for level in levels:
        for jurisdiction in await jurisdictions_db.get_state_jurisdictions(law_source_list.state, level):
            jurisdictions.append(Jurisdiction(id=jurisdiction.jurisdiction_ocdid, name=jurisdiction.name))
    return jurisdictions


async def _jurisdiction_name(jurisdiction_ocdid: str) -> str:
    name = await jurisdictions_db.get_active_jurisdiction_name(jurisdiction_ocdid)
    if name is None:
        raise UnknownJurisdiction(jurisdiction_ocdid)
    return name


async def _law_source(cur: AsyncCursor, jurisdiction_ocdid: str, law_source_id: str) -> SavedLawSource:
    found = await law_sources_db.get_law_source(cur, jurisdiction_ocdid, law_source_id)
    if found is None:
        raise UnknownLawSource(f"No law source {law_source_id} on {jurisdiction_ocdid}")
    return found


async def _record(
    cur: AsyncCursor, jurisdiction_ocdid: str, name: str, before: SavedLawSource | None, after: SavedLawSource | None, user_id: str
) -> None:
    await record_change(
        cur,
        ActivityType.EDIT_JURISDICTION,
        user_id,
        jurisdiction_ocdid,
        Change(
            entity_type=EntityType.JURISDICTION,
            entity_id=jurisdiction_ocdid,
            subject=name,
            fields=[
                FieldChange(
                    field=LAW_SOURCE_FIELD,
                    before=before.model_dump(mode="json") if before else None,
                    after=after.model_dump(mode="json") if after else None,
                )
            ],
        ),
    )
