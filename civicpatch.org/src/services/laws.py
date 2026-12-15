"""A jurisdiction's laws, saved one place or a whole state at a time; each call is one transaction, and each changed
row one activity row."""

import database.blocked_downloads as blocked_downloads_db
import database.jurisdictions as jurisdictions_db
import database.law_versions as law_versions_db
import database.laws as laws_db
from core.law_reads import law_reads
from core.laws import SavedTwice, save_plan
from database.activity import record_change
from database.database import get_pool
from psycopg import AsyncCursor
from pydantic import BaseModel
from schemas.activity import Change, FieldChange
from schemas.claims import EntityType
from schemas.laws import ChangedLaw, LawRead, LawSave, LawsPane, SavedLaws
from database.users import SYSTEM_USER_ID
from shared.schemas import JurisdictionLevel, Law, LawPartLink, SavedLaw
from shared.utils.id_utils import parse_jurisdiction_ocdid, state_jurisdiction_ocdid
from shared.utils.statuses import ActivityType

LAW_FIELD = "law"
DuplicateLaw = laws_db.DuplicateLaw


class UnknownJurisdiction(Exception):
    pass


class UnknownLaw(Exception):
    pass


async def get_laws(jurisdiction_ocdid: str) -> list[SavedLaw]:
    return await laws_db.get_laws(jurisdiction_ocdid)


async def get_state_laws(state: str) -> list[SavedLaw]:
    return await laws_db.get_state_laws(state)


async def get_laws_pane(jurisdiction_ocdid: str) -> LawsPane:
    own = await get_law_reads(jurisdiction_ocdid, await laws_db.get_laws(jurisdiction_ocdid))
    parsed = parse_jurisdiction_ocdid(jurisdiction_ocdid)
    if parsed.level == JurisdictionLevel.STATE:
        return LawsPane(state_laws=[], law_reads=own)
    state = state_jurisdiction_ocdid(parsed.state)
    state_laws = await laws_db.get_laws(state)
    return LawsPane(state_laws=state_laws, law_reads=[*own, *await get_law_reads(state, state_laws)])


async def get_law_reads(jurisdiction_ocdid: str, laws: list[SavedLaw]) -> list[LawRead]:
    """Contract: `laws` are the jurisdiction's own, read by its own pipeline 1 runs."""
    versions = await law_versions_db.get_newest_law_versions(jurisdiction_ocdid)
    parts = await laws_db.get_parts([law.id for law in laws])
    issue = await blocked_downloads_db.get_pending_law_issue(jurisdiction_ocdid)
    return law_reads(laws, parts, versions, issue)


async def save_laws(saves: list[LawSave], user_id: str) -> SavedLaws:
    """Each save sets its place's law of that kind; a replaced law keeps its source."""
    names = await _jurisdiction_names([save.jurisdiction_ocdid for save in saves])
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        existing = await laws_db.get_places_laws(cur, list(names))
        plan = save_plan(saves, existing)
        added = []
        for save in plan.added:
            saved = await laws_db.insert_law(cur, save.jurisdiction_ocdid, save, user_id)
            await record_law_change(cur, save.jurisdiction_ocdid, names[save.jurisdiction_ocdid], LAW_FIELD, None, saved, user_id)
            added.append(saved)
        changed = []
        for before, law in plan.changed:
            after = await laws_db.update_law(cur, before, law)
            await record_law_change(cur, before.jurisdiction_ocdid, names[before.jurisdiction_ocdid], LAW_FIELD, before, after, user_id)
            changed.append(ChangedLaw(before=before, after=after))
    return SavedLaws(added=added, changed=changed, unchanged=plan.unchanged)


async def add_found_laws(jurisdiction_ocdid: str, found: list[Law]) -> list[SavedLaw]:
    """Invariant: a law a person saved is never replaced."""
    names = await _jurisdiction_names([jurisdiction_ocdid])
    saves = [LawSave(jurisdiction_ocdid=jurisdiction_ocdid, **law.model_dump()) for law in found]
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        plan = save_plan(saves, await laws_db.get_places_laws(cur, [jurisdiction_ocdid]))
        added = []
        for save in plan.added:
            saved = await laws_db.insert_law(cur, jurisdiction_ocdid, save, SYSTEM_USER_ID)
            await record_law_change(cur, jurisdiction_ocdid, names[jurisdiction_ocdid], LAW_FIELD, None, saved, SYSTEM_USER_ID)
            added.append(saved)
    return added


async def save_parts(law_id: str, parts: list[LawPartLink], pipeline_run_id: str) -> list[SavedLaw]:
    """A law's table of contents as its run read it, on the law's place. Not logged as an edit: the run is its record."""
    law = await laws_db.get_law_by_id(law_id)
    if law is None:
        raise UnknownLaw(f"No law {law_id}")
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        return await laws_db.save_parts(cur, law, parts, pipeline_run_id)


async def remove_law(jurisdiction_ocdid: str, law_id: str, user_id: str) -> None:
    """Its parts go with it."""
    names = await _jurisdiction_names([jurisdiction_ocdid])
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        before = await laws_db.get_law(cur, jurisdiction_ocdid, law_id)
        if before is None:
            raise UnknownLaw(f"No law {law_id} on {jurisdiction_ocdid}")
        await laws_db.delete_law(cur, jurisdiction_ocdid, law_id)
        await record_law_change(cur, jurisdiction_ocdid, names[jurisdiction_ocdid], LAW_FIELD, before, None, user_id)


async def _jurisdiction_names(jurisdiction_ocdids: list[str]) -> dict[str, str]:
    names: dict[str, str] = {}
    for ocdid in jurisdiction_ocdids:
        if ocdid in names:
            continue
        name = await jurisdictions_db.get_active_jurisdiction_name(ocdid)
        if name is None:
            raise UnknownJurisdiction(ocdid)
        names[ocdid] = name
    return names


async def record_law_change(
    cur: AsyncCursor,
    jurisdiction_ocdid: str,
    name: str,
    field: str,
    before: BaseModel | None,
    after: BaseModel | None,
    user_id: str | None,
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
                    field=field,
                    before=before.model_dump(mode="json") if before else None,
                    after=after.model_dump(mode="json") if after else None,
                )
            ],
        ),
    )
