"""Integration test for get_dashboard's freshness-based coverage split.

`localities` carries `covered_fresh` / `covered_stale` (+ `coverage` = their sum).
`status_counts` (fresh/stale/gap/untracked) mirrors the homepage's MapStatus taxonomy
(core/coverage.py's `classify_map_status`), and `cutoff` surfaces the start of the rolling
freshness window. Real Postgres because it's the pre-aggregated people join + FILTERs.

Run with: mise run tcp-integration
Isolation: sentinel state 'zt', its own state code so another suite's fixtures cannot leak
into get_dashboard()'s whole-state totals; cleaned before/after.
"""

from tests.integration import factories
import datetime
import json
import uuid

import pytest
import pytest_asyncio

from database.dashboard import get_dashboard
from database.database import get_pool

# Freshness is a rolling 3-month window, so fixtures are ages rather than fixed dates —
# absolute dates would silently age into the wrong bucket as the calendar moves.
_NOW = datetime.datetime.now(datetime.timezone.utc)
_FRESH_SCRAPE = _NOW - datetime.timedelta(days=30)
_STALE_SCRAPE = _NOW - datetime.timedelta(days=120)


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        # The posts chain first: `memberships.person_id` is a FK, and these fixtures seat
        # their people now.
        await cur.execute(
            "DELETE FROM memberships m USING posts p "
            "WHERE m.post_id = p.id AND p.jurisdiction_ocdid LIKE 'zt-%'"
        )
        # Before organizations: a source record's organization is ON DELETE RESTRICT (205).
        await cur.execute("DELETE FROM source_records WHERE jurisdiction_ocdid LIKE 'zt-%'")
        for table in ("posts", "divisions", "organizations", "people"):
            await cur.execute(
                f"DELETE FROM {table} WHERE jurisdiction_ocdid LIKE 'zt-%'"
            )
        # `collect_and_publish` mints a run and a changeset per fresh fixture, and
        # `fk_changesets_jurisdiction_ocdid` is ON DELETE RESTRICT — without these the
        # jurisdiction delete below raises and the teardown silently leaves rows behind.
        for _table in ("changesets", "pipeline_runs"):
            await cur.execute(
                f"DELETE FROM {_table} WHERE jurisdiction_ocdid LIKE 'zt%'"
            )
        await cur.execute("DELETE FROM jurisdictions WHERE state = 'zt'")
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def clean_sentinels():
    await _wipe()
    yield
    await _wipe()


async def _insert(ocdid, *, url, collected_at, people=False, level="local"):
    data = json.dumps({"url": url} if url else {})
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            INSERT INTO jurisdictions
                (jurisdiction_ocdid, state, level, data, updated_at, status)
            VALUES (%s, 'zt', %s, %s, now(), 'active')
            """,
            (ocdid, level, data),
        )
        if people:
            # Seated, not merely present: "has people" is an open membership now, so a person
            # with no seat does not count — which is what the column used to hide.
            await cur.execute(
                """
                WITH p AS (
                    INSERT INTO people (id, jurisdiction_ocdid, name, updated_at)
                    VALUES (gen_random_uuid(), %(ocdid)s, 'x', now())
                    RETURNING id
                ), o AS (
                    INSERT INTO organizations (jurisdiction_ocdid, name)
                    VALUES (%(ocdid)s, 'zt') RETURNING id
                ), d AS (
                    INSERT INTO divisions (ocdid, jurisdiction_ocdid)
                    VALUES (%(division)s, %(ocdid)s) RETURNING ocdid
                ), s AS (
                    INSERT INTO posts
                        (id, jurisdiction_ocdid, organization_id, role_id, division_ocdid)
                    SELECT post_id_of_key(o.id, 'mayor', d.ocdid), %(ocdid)s, o.id, 'mayor',
                           d.ocdid
                    FROM o, d
                    RETURNING id, organization_id
                )
                INSERT INTO memberships
                    (post_id, organization_id, person_id, opened_at)
                SELECT s.id, s.organization_id, p.id, now() FROM s, p
                """,
                {"ocdid": ocdid, "division": ocdid.replace("ocd-jurisdiction", "ocd-division")},
            )
        await conn.commit()

    # Freshness is derived from published collection changesets now, not from a column a
    # fixture can set. `collected_at=None` means never collected, which is a real state.
    if collected_at is not None:
        await factories.collect_and_publish(ocdid, collected_at)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_localities_split_fresh_stale_and_coverage():
    await _insert("zt-fresh", url="https://f", collected_at=_FRESH_SCRAPE, people=True)
    await _insert("zt-stale", url="https://s", collected_at=_STALE_SCRAPE, people=True)
    await _insert("zt-gap", url="https://n", collected_at=None, people=False)

    data = await get_dashboard()

    localities = data["states"]["zt"]["civicpatch"]["localities"]
    assert localities["known"] == 3
    assert localities["scrapeable"] == 3
    assert localities["covered_fresh"] == 1  # zt-fresh
    assert localities["covered_stale"] == 1  # zt-stale
    assert localities["covered"] == 2  # covered_fresh + covered_stale (zt-gap excluded)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_never_scraped_with_people_counts_as_stale():
    # Never collected = officials arrived via sync, never scraped by us.
    await _insert("zt-fresh", url="https://f", collected_at=_FRESH_SCRAPE, people=True)
    await _insert("zt-null", url="https://n", collected_at=None, people=True)

    civicpatch = (await get_dashboard())["states"]["zt"]["civicpatch"]

    assert civicpatch["localities"]["covered_stale"] == 1  # zt-null
    assert civicpatch["status_counts"]["stale"] == 1
    # every known jurisdiction lands in exactly one status bucket
    assert sum(civicpatch["status_counts"].values()) == civicpatch["localities"]["known"]


@pytest.mark.asyncio
@pytest.mark.integration
async def test_status_counts_and_cutoff():
    await _insert("zt-fresh", url="https://f", collected_at=_FRESH_SCRAPE, people=True)
    await _insert("zt-stale", url="https://s", collected_at=_STALE_SCRAPE, people=True)
    await _insert("zt-gap", url="https://n", collected_at=None, people=False)
    await _insert("zt-untracked", url=None, collected_at=None, people=False)

    data = await get_dashboard()

    civicpatch = data["states"]["zt"]["civicpatch"]
    assert civicpatch["status_counts"] == {
        "fresh": 1,       # zt-fresh
        "stale": 1,       # zt-stale
        "gap": 1,         # zt-gap: has a url, no people
        "untracked": 1,   # zt-untracked: no url, no people
    }
    # The reported cutoff is what the frontend renders as "Fresh = scraped after X", so it
    # has to be the same boundary that produced the split above — assert that relationship
    # rather than an exact timestamp, which is server-computed at query time.
    cutoff = datetime.datetime.fromisoformat(civicpatch["cutoff"])
    assert _STALE_SCRAPE < cutoff < _FRESH_SCRAPE


@pytest.mark.asyncio
@pytest.mark.integration
async def test_needs_review_counts_open_review_pool_changesets():
    # An open, unpublished scrape changeset — start_run + complete_run without the
    # publish step collect_and_publish takes — is exactly AVAILABLE_FOR_REVIEW's pool.
    # register_scrape_changeset mints the changeset alone; AVAILABLE_FOR_REVIEW also
    # requires a source_records row, which only ingest's own writer produces.
    await _insert("zt-awaiting", url="https://a", collected_at=None, people=False)
    run_id = await factories.start_run("zt-awaiting")
    changeset_id = await factories.complete_run(run_id)

    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        organization_id = await factories.default_organization(cur, "zt-awaiting")
        await cur.execute(
            """
            INSERT INTO source_records
                (changeset_id, jurisdiction_ocdid, name, label, source_url, organization_id, person_id)
            VALUES (%s, 'zt-awaiting', 'A Name', 'Mayor', 'https://a', %s, gen_random_uuid())
            """,
            (changeset_id, organization_id),
        )
        await conn.commit()

    civicpatch = (await get_dashboard())["states"]["zt"]["civicpatch"]
    assert civicpatch["needs_review"] == 1


@pytest.mark.asyncio
@pytest.mark.integration
async def test_municipalities_and_counties_split():
    # Hawaii-shaped: a state with county-level jurisdictions as the real government unit
    # alongside (in general) municipalities — the split must key strictly off level, not
    # just "whichever level this state happens to use".
    await _insert("zt-muni-fresh", url="https://m", collected_at=_FRESH_SCRAPE, people=True)
    await _insert(
        "zt-county-fresh", url="https://c", collected_at=_FRESH_SCRAPE, people=True,
        level="counties",
    )
    await _insert("zt-county-gap", url="https://n", collected_at=None, level="counties")

    civicpatch = (await get_dashboard())["states"]["zt"]["civicpatch"]

    assert civicpatch["municipalities"] == {
        "known": 1,
        "status_counts": {"fresh": 1, "stale": 0, "gap": 0, "untracked": 0},
    }
    assert civicpatch["counties"] == {
        "known": 2,
        "status_counts": {"fresh": 1, "stale": 0, "gap": 1, "untracked": 0},
    }
    # The merged top-level fields stay level-agnostic, for the map/leaderboard.
    assert civicpatch["localities"]["known"] == 3


@pytest.mark.asyncio
@pytest.mark.integration
async def test_needs_review_excludes_published_changesets():
    # collect_and_publish's changeset is resolved (published), so it never enters the
    # pool — needs_review must stay 0, not double-count what covered_fresh already counts.
    await _insert("zt-fresh", url="https://f", collected_at=_FRESH_SCRAPE, people=True)

    civicpatch = (await get_dashboard())["states"]["zt"]["civicpatch"]
    assert civicpatch["needs_review"] == 0


@pytest.mark.asyncio
@pytest.mark.integration
async def test_last_collected_at_is_the_states_newest_collection():
    await _insert("zt-fresh", url="https://f", collected_at=_FRESH_SCRAPE, people=True)
    await _insert("zt-stale", url="https://s", collected_at=_STALE_SCRAPE, people=True)
    await _insert("zt-gap", url="https://n", collected_at=None, people=False)

    civicpatch = (await get_dashboard())["states"]["zt"]["civicpatch"]

    assert datetime.datetime.fromisoformat(civicpatch["last_collected_at"]) == _FRESH_SCRAPE


@pytest.mark.asyncio
@pytest.mark.integration
async def test_last_collected_at_is_null_for_a_never_collected_state():
    await _insert("zt-gap", url="https://n", collected_at=None, people=False)

    civicpatch = (await get_dashboard())["states"]["zt"]["civicpatch"]

    assert civicpatch["last_collected_at"] is None
