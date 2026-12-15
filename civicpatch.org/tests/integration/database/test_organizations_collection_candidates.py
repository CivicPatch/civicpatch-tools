"""Who is due for organizations collection: read by pipeline 1, with a law version, its own or its state's,
newer than the newest its answer was read from, or with no answer yet; never a state; least recently tried
first. Real Postgres: the jsonb date, the version and run joins are SQL.

Isolation: sentinel state 'zz', cleaned before and after.
"""

import json
from datetime import datetime, timezone

import pytest
import pytest_asyncio
import database.laws as laws_db
from database.database import get_pool
from database.governing_law import get_organizations_collection_candidates
from services.extras_organizations import get_law_versions_read
from database.issues import upsert_issue
from database.law_versions import record_law_versions_read
from database.pipeline_runs import has_unfinished_run
from database.users import SYSTEM_USER_ID
from shared.schemas import Law, LawKind, LawPartLink
from shared.utils.statuses import PipelineRunKind

from tests.integration import factories

_NEVER_ORG = "ocd-jurisdiction/country:us/state:zz/place:zz_never_org/government"
_STALE_ORG = "ocd-jurisdiction/country:us/state:zz/place:zz_stale_org/government"
_FRESH_ORG = "ocd-jurisdiction/country:us/state:zz/place:zz_fresh_org/government"
_UNREAD = "ocd-jurisdiction/country:us/state:zz/place:zz_unread/government"
_STATE = "ocd-jurisdiction/country:us/state:zz/government"
_ALL = [_NEVER_ORG, _STALE_ORG, _FRESH_ORG, _UNREAD, _STATE]
_JANUARY = datetime(2026, 1, 1, tzinfo=timezone.utc)
_JUNE = datetime(2026, 6, 1, tzinfo=timezone.utc)


def _organizations(newest_law_version_seen_at: datetime) -> str:
    return json.dumps({"posts": [], "extras": {"newest_law_version_seen_at": newest_law_version_seen_at.isoformat()}})


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "DELETE FROM pipeline_run_issues WHERE pipeline_run_id IN (SELECT id FROM pipeline_runs WHERE jurisdiction_ocdid = ANY(%s))",
            (_ALL,),
        )
        await cur.execute("DELETE FROM laws WHERE jurisdiction_ocdid = ANY(%s)", (_ALL,))
        await cur.execute("DELETE FROM blobs WHERE bucket = %s", (factories.LAW_TEXT_BUCKET,))
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = ANY(%s)", (_ALL,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = ANY(%s)", (_ALL,))
        await conn.commit()


async def _law_with_version(ocdid: str, kind: LawKind, run_id: str, first_seen_at: datetime) -> None:
    """A law with one version, stored and read by the run."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        law = await laws_db.insert_law(cur, ocdid, Law(kind=kind, url=f"https://zz.gov/{kind.value}"), SYSTEM_USER_ID)
        await conn.commit()
    version_id = await factories.law_version(law.id, run_id, first_seen_at)
    await record_law_versions_read(run_id, [version_id])


@pytest_asyncio.fixture(autouse=True)
async def _seeded():
    await _wipe()
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        for ocdid, level, orgs in [
            (_NEVER_ORG, "local", None),
            (_STALE_ORG, "local", _organizations(_JANUARY)),
            (_FRESH_ORG, "local", _organizations(_JANUARY)),
            (_UNREAD, "local", None),
            (_STATE, "state", None),
        ]:
            await cur.execute(
                """INSERT INTO jurisdictions (jurisdiction_ocdid, state, level, data, extras_organizations, updated_at)
                   VALUES (%s, 'zz', %s, %s, %s, now())""",
                (ocdid, level, json.dumps({"name": ocdid}), orgs),
            )
        await conn.commit()
    for ocdid, charter_seen_at in [(_NEVER_ORG, _JANUARY), (_STALE_ORG, _JUNE), (_FRESH_ORG, _JANUARY)]:
        run_id = await factories.collected_laws(ocdid, days_ago=10)
        await _law_with_version(ocdid, LawKind.CHARTER, run_id, charter_seen_at)
    yield
    await _wipe()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_place_with_no_answer_and_one_with_a_newer_law_version_are_due():
    candidates = [c.jurisdiction_ocdid for c in await get_organizations_collection_candidates("zz", None, None)]

    assert candidates == [_NEVER_ORG, _STALE_ORG]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_place_pipeline_1_has_not_read_is_not_a_candidate_even_with_its_states_statutes():
    state_run = await factories.collected_laws(_STATE, days_ago=10)
    await _law_with_version(_STATE, LawKind.STATUTE, state_run, _JANUARY)

    candidates = [c.jurisdiction_ocdid for c in await get_organizations_collection_candidates("zz", None, None)]

    assert _UNREAD not in candidates
    assert _STATE not in candidates


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_newer_version_of_the_states_statutes_a_places_run_read_makes_it_due():
    fresh_run = await factories.collected_laws(_FRESH_ORG, days_ago=5)
    await _law_with_version(_STATE, LawKind.STATUTE, fresh_run, _JUNE)

    candidates = [c.jurisdiction_ocdid for c in await get_organizations_collection_candidates("zz", None, None)]

    assert candidates == [_FRESH_ORG, _NEVER_ORG, _STALE_ORG]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_newer_statute_version_the_states_own_run_read_makes_its_read_places_due():
    state_run = await factories.collected_laws(_STATE, days_ago=5)
    await _law_with_version(_STATE, LawKind.STATUTE, state_run, _JUNE)

    candidates = [c.jurisdiction_ocdid for c in await get_organizations_collection_candidates("zz", None, None)]

    assert sorted(candidates) == sorted([_FRESH_ORG, _NEVER_ORG, _STALE_ORG])


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_newer_version_the_places_latest_run_no_longer_read_makes_it_not_due():
    earlier = await factories.collected_laws(_FRESH_ORG, days_ago=8)
    latest = await factories.collected_laws(_FRESH_ORG, days_ago=5)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        statutes = await laws_db.insert_law(cur, _STATE, Law(kind=LawKind.STATUTE, url="https://zz.gov/statutes"), SYSTEM_USER_ID)
        kept = await laws_db.insert_part(cur, statutes, LawPartLink(url="https://zz.gov/statutes/chapter-1", name="Chapter 1"), 1, earlier)
        dropped = await laws_db.insert_part(cur, statutes, LawPartLink(url="https://zz.gov/statutes/chapter-2", name="Chapter 2"), 2, earlier)
        await conn.commit()
    kept_version = await factories.law_version(kept.id, earlier, _JANUARY)
    dropped_version = await factories.law_version(dropped.id, earlier, _JUNE)
    await record_law_versions_read(earlier, [kept_version, dropped_version])
    await record_law_versions_read(latest, [kept_version])

    candidates = [c.jurisdiction_ocdid for c in await get_organizations_collection_candidates("zz", None, None)]

    assert candidates == [_NEVER_ORG, _STALE_ORG]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_organizations_collection_in_flight_is_not_a_candidate():
    await factories.start_run(_NEVER_ORG, kind=PipelineRunKind.ORGANIZATIONS_COLLECTOR)

    assert [c.jurisdiction_ocdid for c in await get_organizations_collection_candidates("zz", None, None)] == [_STALE_ORG]
    assert await has_unfinished_run(_NEVER_ORG, PipelineRunKind.ORGANIZATIONS_COLLECTOR)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_limit_is_kept():
    assert len(await get_organizations_collection_candidates("zz", 1, None)) == 1


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_place_this_batch_tried_is_not_claimed_again_by_it_but_a_new_batch_may():
    run_id = await factories.start_run(_NEVER_ORG, kind=PipelineRunKind.ORGANIZATIONS_COLLECTOR, state_batch_id="batch-1")
    await factories.fail_run(run_id)

    assert [c.jurisdiction_ocdid for c in await get_organizations_collection_candidates("zz", None, "batch-1")] == [_STALE_ORG]
    assert _NEVER_ORG in [c.jurisdiction_ocdid for c in await get_organizations_collection_candidates("zz", None, "batch-2")]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_people_collector_run_does_not_block_organizations_collection():
    await factories.start_run(_NEVER_ORG, kind=PipelineRunKind.PEOPLE_COLLECTOR)

    assert [c.jurisdiction_ocdid for c in await get_organizations_collection_candidates("zz", None, None)] == [_NEVER_ORG, _STALE_ORG]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_place_whose_governing_law_issue_waits_is_still_a_candidate():
    """Pipeline 2 reads the law pipeline 1 stored; the issue waits for a person."""
    run_id = await factories.start_run(_NEVER_ORG, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    await factories.fail_run(run_id)
    await upsert_issue(run_id, factories.source_blocked_issue())

    assert [c.jurisdiction_ocdid for c in await get_organizations_collection_candidates("zz", None, None)] == [_NEVER_ORG, _STALE_ORG]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_least_recently_tried_comes_first():
    run_id = await factories.start_run(_NEVER_ORG, kind=PipelineRunKind.ORGANIZATIONS_COLLECTOR)
    await factories.fail_run(run_id)
    await factories.backdate_run(run_id, 2)

    assert [c.jurisdiction_ocdid for c in await get_organizations_collection_candidates("zz", None, None)] == [_STALE_ORG, _NEVER_ORG]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_pipeline_2_reads_the_places_versions_then_its_states_and_a_state_only_its_own():
    state_run = await factories.collected_laws(_STATE, days_ago=5)
    await _law_with_version(_STATE, LawKind.STATUTE, state_run, _JUNE)

    place = await get_law_versions_read(_FRESH_ORG)
    state = await get_law_versions_read(_STATE)

    assert [version.kind for version in place] == [LawKind.CHARTER, LawKind.STATUTE]
    assert [version.kind for version in state] == [LawKind.STATUTE]
