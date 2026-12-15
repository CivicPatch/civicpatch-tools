from typing import LiteralString, cast

from pydantic import BaseModel

from database.changeset_predicates import (
    NO_ATTEMPT_IN_FLIGHT,
    OLDEST_ATTEMPT_FIRST,
    attempts_join,
    due_after_days,
    settings_join,
)
from database.database import get_pool
from database.law_versions import versions_read_sql
from shared.schemas import JurisdictionLevel
from shared.utils.statuses import PipelineRunKind, PipelineRunStatus


async def get_jurisdiction_name(jurisdiction_ocdid: str) -> str | None:
    """None for an unknown or inactive jurisdiction."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT data->>'name' FROM jurisdictions WHERE jurisdiction_ocdid = %s AND status = 'active'",
            (jurisdiction_ocdid,),
        )
        row = await cur.fetchone()
    if row is None:
        return None
    return row[0] or ""


class CollectionCandidate(BaseModel):
    jurisdiction_ocdid: str
    name: str


# A place's pipeline 1 run that ended well: its laws' versions are stored, or it found none to store.
_LAW_COLLECTOR_SUCCEEDED = (
    "SELECT 1 FROM pipeline_runs done WHERE done.jurisdiction_ocdid = j.jurisdiction_ocdid "
    f"AND done.kind = '{PipelineRunKind.GOVERNING_LAW_COLLECTOR.value}' AND done.status = '{PipelineRunStatus.SUCCESS.value}'"
)
# Invariant: a closed enum's value, never input, so it may be spliced.
_STATE_LEVEL = cast(LiteralString, JurisdictionLevel.STATE.value)
_PLACES_STATE_OCDID: LiteralString = (
    "(SELECT states.jurisdiction_ocdid FROM jurisdictions states "
    f"WHERE states.state = j.state AND states.level = '{_STATE_LEVEL}')"
)
# Contract: the newest version pipeline 2 reads for the place: its own laws' and its state's, each as its own run read them.
_NEWEST_LAW_VERSION: LiteralString = (
    "(SELECT max(law_versions.first_seen_at) FROM law_versions WHERE law_versions.id IN ("
    + versions_read_sql("j.jurisdiction_ocdid")
    + ") OR law_versions.id IN ("
    + versions_read_sql(_PLACES_STATE_OCDID)
    + "))"
)


async def get_collection_candidates(state: str, limit: int | None, state_batch_id: str | None) -> list[CollectionCandidate]:
    """Pipeline 1's: the state's places it has not read, or not within the cadence."""
    return await _candidates(
        PipelineRunKind.GOVERNING_LAW_COLLECTOR,
        f"""
        NOT EXISTS ({_LAW_COLLECTOR_SUCCEEDED}
                    AND done.finished_at >= now() - make_interval(days => {due_after_days(PipelineRunKind.GOVERNING_LAW_COLLECTOR)}))
        """,
        {"state": state, "limit": limit, "state_batch_id": state_batch_id},
    )


async def get_organizations_collection_candidates(
    state: str, limit: int | None, state_batch_id: str | None
) -> list[CollectionCandidate]:
    """Pipeline 2's: the state's places pipeline 1 has read, with a law version newer than the newest their
    answer was read from, or with no answer yet. A pending pipeline 1 issue does not hold a place: pipeline 2
    reads the versions that were stored, and the issue waits for a person."""
    return await _candidates(
        PipelineRunKind.ORGANIZATIONS_COLLECTOR,
        f"""
        EXISTS ({_LAW_COLLECTOR_SUCCEEDED})
        AND {_NEWEST_LAW_VERSION}
            > COALESCE((j.extras_organizations->'extras'->>'newest_law_version_seen_at')::timestamptz, '-infinity')
        """,
        {"state": state, "limit": limit, "state_batch_id": state_batch_id},
    )


async def _candidates(kind: PipelineRunKind, due: LiteralString, params: dict[str, object]) -> list[CollectionCandidate]:
    """Every pipeline's candidates read alike: active places below the state, none of this kind in flight
    or already tried in this batch (`state_batch_id`), then the pipeline's own `due` rule; least recently
    tried first."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"""
            SELECT j.jurisdiction_ocdid, j.data->>'name' AS name
            FROM jurisdictions j
            {attempts_join(kind)}
            {settings_join(kind)}
            WHERE j.state = %(state)s AND j.status = 'active' AND j.level <> 'state'
              AND {NO_ATTEMPT_IN_FLIGHT}
              AND NOT EXISTS (
                  SELECT 1 FROM pipeline_runs tried
                  WHERE tried.jurisdiction_ocdid = j.jurisdiction_ocdid AND tried.kind = %(kind)s
                    AND tried.state_batch_id = %(state_batch_id)s
              )
              AND {due}
            ORDER BY {OLDEST_ATTEMPT_FIRST}
            LIMIT %(limit)s
            """,
            {**params, "kind": kind},
        )
        return [CollectionCandidate(jurisdiction_ocdid=row[0], name=row[1] or "") for row in await cur.fetchall()]
