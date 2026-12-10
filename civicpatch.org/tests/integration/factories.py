"""Row builders for integration tests, driven through the writers production actually uses.

Runs are why this module exists. A run starts with **no changeset**: `register_run` has no
`changeset_id` parameter at all, and one is minted only at ingest, only on success, by
`register_scrape_changeset`. Tests that hand-rolled
`INSERT INTO pipeline_runs (..., changeset_id)` described a row only migration 169's backfill
ever produced, so readers that broke on real in-flight runs stayed green — see
`test_a_run_in_flight_has_no_changeset_yet`.

Going through the real writers is the point: a fixture that restates the schema is a second,
unenforced claim about it, and it drifts the moment the writer changes.

Backdating is the one thing done in raw SQL. Windows are a test concern; production never moves
a row through time.
"""

import json
import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from core.jurisdiction_search import build_search_text
from core.projection.facts import PostKey
from core.projection.membership_details import MembershipSource
from shared.utils.membership_ids import membership_id
from database import memberships, organizations, posts, projection
from database.changesets import create_roster_edit_changeset, register_scrape_changeset
from database.blobs import insert_blob
from database.database import get_pool
from database.law_versions import insert_law_version
from database.pipeline_runs import register_run, update_pipeline_run_status
from database.source_records import insert_source_records
from core.pipeline_run_issues.issue import CostCapIssue, PipelineErrorIssue, RosterMissIssue, SourceBlockedIssue
from shared.utils.run_reports import CostCapDetail, FailureDetail, MissDetail, Missing, TriedReason, TriedUrl
from shared.utils.issue_types import IssueType
from shared.utils.statuses import PipelineRunKind, PipelineRunStatus


class SeededMembership(BaseModel):
    """What `bind_membership` lays down: one open membership row, as a test wants it."""

    person_id: str
    membership_label: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    sources: list[MembershipSource] = []


async def seed_jurisdiction(
    jurisdiction_ocdid: str, state: str, name: str = "Zy Place", level: str = "local"
) -> None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            INSERT INTO jurisdictions (jurisdiction_ocdid, state, level, name, data, search_text, updated_at)
            VALUES (%s, %s, %s, %s, %s::jsonb, %s, now())
            ON CONFLICT (jurisdiction_ocdid) DO NOTHING
            """,
            (jurisdiction_ocdid, state, level, name, f'{{"name": "{name}"}}', build_search_text({"name": name}, state, None)),
        )
        await conn.commit()


async def start_run(
    jurisdiction_ocdid: str,
    *,
    status: str = PipelineRunStatus.INIT,
    progress: int = 0,
    created_by_user_id: str | None = None,
    kind: PipelineRunKind = PipelineRunKind.PEOPLE_COLLECTOR,
    state_batch_id: str | None = None,
) -> str:
    """An attempt in flight: no changeset, no `finished_at`, exactly as production starts one."""
    run_id = str(uuid.uuid4())
    await register_run(
        run_id, kind, jurisdiction_ocdid, {}, created_by_user_id, status, progress, state_batch_id=state_batch_id
    )
    return run_id


async def fail_run(run_id: str) -> None:
    """A run that died. It reaches no ingest, so it mints no changeset and is in no proposal count."""
    await update_pipeline_run_status(run_id, PipelineRunStatus.ERROR.value)


async def complete_run(run_id: str) -> str:
    """A run that reached ingest: mint the proposal, link it, then report the terminal status."""
    changeset_id = await register_scrape_changeset(run_id)
    await update_pipeline_run_status(run_id, PipelineRunStatus.SUCCESS.value)
    return changeset_id


async def backdate_run(run_id: str, days: int) -> None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            UPDATE pipeline_runs
            SET created_at = now() - make_interval(days => %s),
                updated_at = now() - make_interval(days => %s)
            WHERE id = %s
            """,
            (days, days, run_id),
        )
        await conn.commit()


async def collected_laws(jurisdiction_ocdid: str, days_ago: int) -> str:
    """A pipeline 1 run that ended well `days_ago`, as one that stored a place's law versions does."""
    run_id = await start_run(jurisdiction_ocdid, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    await update_pipeline_run_status(run_id, PipelineRunStatus.SUCCESS.value)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            UPDATE pipeline_runs
            SET created_at = now() - make_interval(days => %s),
                finished_at = now() - make_interval(days => %s)
            WHERE id = %s
            """,
            (days_ago, days_ago, run_id),
        )
        await conn.commit()
    return run_id


# Every text `law_version` stores is in this bucket, so a test wipes them by it.
LAW_TEXT_BUCKET = "zz-factory-law-texts"


async def law_version(law_id: str, run_id: str, first_seen_at: datetime) -> str:
    """A version of the law with a text of its own, first seen then."""
    key = str(uuid.uuid4())
    text = await insert_blob(LAW_TEXT_BUCKET, key, key, "text/markdown", 1)
    version = await insert_law_version(law_id, f"https://zz.gov/{key}", text.id, text.id, run_id)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("UPDATE law_versions SET first_seen_at = %s WHERE id = %s", (first_seen_at, version.id))
        await conn.commit()
    return version.id


async def backdate_changeset(changeset_id: str, days: int) -> None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            UPDATE changesets
            SET created_at = now() - make_interval(days => %s),
                updated_at = now() - make_interval(days => %s)
            WHERE id::text = %s
            """,
            (days, days, changeset_id),
        )
        await conn.commit()


async def collect_and_publish(jurisdiction_ocdid: str, collected_at) -> str:
    """A published collection changeset dated `collected_at` — what makes a jurisdiction fresh.

    Freshness used to be `jurisdictions.scraped_at`, a column a fixture could just set. It is
    derived now — `max(updated_at)` over published collection changesets — so a fixture has to
    produce the thing it derives from rather than the cache of it.

    The run and the changeset come from the real writers; only the dates are raw SQL, the same
    licence `backdate_run` takes. Pass `collected_at=None` for a jurisdiction that has been
    collected but never published, which is a different fixture from never collected at all.
    """
    run_id = await start_run(jurisdiction_ocdid)
    changeset_id = await complete_run(run_id)
    if collected_at is None:
        return changeset_id
    pool = await get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            "UPDATE changesets SET published_at = now(), updated_at = %s WHERE id::text = %s",
            (collected_at, changeset_id),
        )
    return changeset_id


_INSERT_MEMBERSHIP = """
    INSERT INTO memberships
        (id, post_id, organization_id, person_id, label, start_date, end_date,
         opened_at, sources)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
    ON CONFLICT (person_id, organization_id) WHERE closed_at IS NULL
    DO UPDATE SET opened_at = memberships.opened_at
    RETURNING id::text
"""


async def bind_membership(
    cur, member: SeededMembership, post_id: str, organization_id: str, opened_at
) -> str:
    """One open membership, as the writer would lay it down. Returns its id.

    A row, not a publish: what a test needs here is a membership to read back, and going
    through the fold would mean seeding the facts behind it as well.
    """
    await cur.execute(
        _INSERT_MEMBERSHIP,
        (
            membership_id(member.person_id, post_id),
            post_id,
            organization_id,
            member.person_id,
            member.membership_label,
            member.start_date,
            member.end_date,
            opened_at,
            json.dumps([source.model_dump() for source in member.sources]),
        ),
    )
    row = await cur.fetchone()
    assert row is not None
    return row[0]


async def seed_post(
    cur, jurisdiction_ocdid: str, organization_id: str, role_id: str, division_ocdid: str
) -> str:
    """Make sure this post exists, as the rebuild would mint it. Returns its id."""
    role_label = role_id.replace("-", " ").title()
    await posts.create_if_absent(cur, jurisdiction_ocdid, organization_id, role_id, division_ocdid, role_label)
    return PostKey(organization_id=organization_id, role_id=role_id, division_ocdid=division_ocdid).post_id


async def default_organization(cur, jurisdiction_ocdid: str) -> str:
    """The jurisdiction's default organization, created when a raw-inserted jurisdiction has none."""
    await cur.execute(
        """
        SELECT id::text FROM organizations WHERE jurisdiction_ocdid = %s
        ORDER BY meta_is_default DESC, sort_order, name LIMIT 1
        """,
        (jurisdiction_ocdid,),
    )
    row = await cur.fetchone()
    if row:
        return row[0]
    await cur.execute(
        """
        INSERT INTO organizations (jurisdiction_ocdid, name, meta_is_default)
        VALUES (%s, 'Officers', true) RETURNING id::text
        """,
        (jurisdiction_ocdid,),
    )
    created = await cur.fetchone()
    assert created is not None
    return created[0]


async def hand_edit(jurisdiction_ocdid: str, user_id: str) -> str:
    """A born-published roster edit to file a test's claims under: every claim names its act."""
    changeset_id = str(uuid.uuid4())
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await create_roster_edit_changeset(cur, changeset_id, jurisdiction_ocdid, user_id)
        await conn.commit()
    return changeset_id

async def published_scrape(
    jurisdiction_ocdid: str, at, records: dict[str, list[dict]]
) -> str:
    """A published scrape changeset dated `at`, and its source records keyed by person id, each
    with its identity row. What has to exist before a person exists to the fold. Returns the
    changeset id."""
    changeset_id = str(uuid.uuid4())
    pool = await get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            "INSERT INTO changesets "
            "  (id, jurisdiction_ocdid, kind, created_at, updated_at, published_at) "
            "VALUES (%s, %s, 'scrape', %s, %s, %s)",
            (changeset_id, jurisdiction_ocdid, at, at, at),
        )
    await insert_source_records(changeset_id, jurisdiction_ocdid, records)
    # The insert stamps `now()`; a scrape dated `at` has records dated `at`, as a real one does.
    async with pool.connection() as conn:
        await conn.execute(
            "UPDATE source_records SET created_at = %s WHERE changeset_id = %s",
            (at, changeset_id),
        )
    return changeset_id


async def published_source_record(
    jurisdiction_ocdid: str,
    organization_id: str,
    person_id: str,
    name: str,
    label: str,
    page: str,
    at,
    **fields,
) -> str:
    """One person's record from one page, under its own published scrape. `fields` is whatever
    else the page said (`phone`, `other_names`, ...)."""
    return await published_scrape(
        jurisdiction_ocdid,
        at,
        {
            person_id: [
                {
                    "name": name,
                    "label": label,
                    "source_url": page,
                    "url": page,
                    "organization_id": organization_id,
                    **fields,
                }
            ]
        },
    )


def sources_of(labels: list[str]) -> str:
    """`memberships.sources` for labels with no page, as jsonb text for a raw insert."""
    return json.dumps([{"url": None, "note": label} for label in labels])


def pipeline_error_issue(error: str = "boom") -> PipelineErrorIssue:
    return PipelineErrorIssue(data=FailureDetail(error=error))


def cost_cap_issue() -> CostCapIssue:
    return CostCapIssue(data=CostCapDetail(spent_usd=Decimal("0.5000"), cap_usd=Decimal("0.5000")))


def source_blocked_issue(url: str = "https://law") -> SourceBlockedIssue:
    tried = [TriedUrl(url=url, reason=TriedReason.REFUSED)]
    return SourceBlockedIssue(data=MissDetail(missing=Missing.CHARTER, tried=tried, skipped_urls=[]))


def no_roster_found_issue() -> RosterMissIssue:
    return RosterMissIssue(issue_type=IssueType.NO_ROSTER_FOUND, data=MissDetail(missing=Missing.ROSTER, tried=[], skipped_urls=[]))
