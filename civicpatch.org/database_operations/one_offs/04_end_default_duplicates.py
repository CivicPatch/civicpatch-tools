"""End default-organization memberships whose person a scrape has since placed in a real organization.

    cd ~/cp-infrastructure && mise run prod-backfill < <this file>            # dry
    cd ~/cp-infrastructure && mise run prod-backfill -- --apply < <this file>

Dry by default. `--apply` writes; `--limit n` stops after n places.

A person filed in the default organization, by migration 215's backfill or by an earlier scrape,
and later placed in the same role in a real organization holds the role twice: a membership ends
only when its own organization is read again, and the later scrape read only the real one.

This withdraws the published default records behind each such duplicate, under one rollback
changeset per place, then re-derives the place. Only a person whose sole open default membership is
the duplicated role is touched, so a second office held in the default stays. Undo is rolling
back the rollback.
"""

import argparse
import asyncio
import sys
from collections import defaultdict
from datetime import datetime, timezone

sys.path.insert(0, "/app/src")

from core.projection.facts import EntityType  # noqa: E402
from core.projection.live_facts import live_facts  # noqa: E402
from database import changesets as changesets_db  # noqa: E402
from database.claims import withdraw_facts  # noqa: E402
from database.database import get_pool  # noqa: E402
from database.facts import load_facts  # noqa: E402
from database.users import SYSTEM_USER_ID  # noqa: E402
from services.publish import publish_roster  # noqa: E402
from shared.utils.id_utils import make_id  # noqa: E402

COMMENT = "Default-organization record, superseded by a scrape that placed this person in the same role"

# Their default record is a second office, not a duplicate: Roseburg's council also sits as the Urban
# Renewal Agency board, and Whiting's clerk record also carries Treasurer.
SKIPPED_PLACES = frozenset({
    "ocd-jurisdiction/country:us/state:or/place:roseburg/government",
    "ocd-jurisdiction/country:us/state:vt/place:whiting/government",
})

_CANDIDATES = """
    WITH open_memberships AS (
        SELECT m.person_id, p.role_id, o.meta_is_default, o.id AS organization_id, o.jurisdiction_ocdid
        FROM memberships m
        JOIN posts p ON p.id = m.post_id
        JOIN organizations o ON o.id = m.organization_id
        WHERE m.closed_at IS NULL
    ),
    sole_default AS (
        SELECT person_id
        FROM open_memberships
        WHERE meta_is_default
        GROUP BY person_id
        HAVING count(*) = 1
    ),
    duplicates AS (
        SELECT DISTINCT d.person_id, d.organization_id, d.jurisdiction_ocdid
        FROM open_memberships d
        JOIN sole_default s ON s.person_id = d.person_id
        JOIN open_memberships r
          ON r.person_id = d.person_id AND r.role_id = d.role_id AND NOT r.meta_is_default
        WHERE d.meta_is_default
    )
    SELECT d.jurisdiction_ocdid, r.id::text
    FROM duplicates d
    JOIN source_records r ON r.person_id = d.person_id AND r.organization_id = d.organization_id
    JOIN changesets c ON c.id = r.changeset_id
    WHERE c.published_at IS NOT NULL
    ORDER BY 1
"""


async def candidate_records() -> dict[str, list[str]]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(_CANDIDATES)
        rows = await cur.fetchall()
    by_place: dict[str, list[str]] = defaultdict(list)
    for jurisdiction_ocdid, record_id in rows:
        by_place[jurisdiction_ocdid].append(record_id)
    return by_place


async def live_record_ids(jurisdiction_ocdid: str, record_ids: list[str]) -> list[str]:
    """Those not already withdrawn, so a second run writes nothing."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        facts = await load_facts(cur, jurisdiction_ocdid, datetime.now(timezone.utc))
    live = {record.id for record in live_facts(facts).records}
    return [record_id for record_id in record_ids if record_id in live]


async def withdraw_and_rederive(jurisdiction_ocdid: str, record_ids: list[str]) -> None:
    rollback_id = make_id()
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await changesets_db.register_rollback_changeset(cur, rollback_id, jurisdiction_ocdid, SYSTEM_USER_ID, COMMENT)
        await withdraw_facts(cur, EntityType.SOURCE_RECORD, record_ids, SYSTEM_USER_ID, rollback_id, COMMENT)
        await conn.commit()
    await publish_roster(jurisdiction_ocdid=jurisdiction_ocdid, changeset_id=rollback_id, resolved_by_user_id=SYSTEM_USER_ID)


async def main(*, apply: bool, limit: int | None) -> None:
    by_place = await candidate_records()
    kept = [(place, ids) for place, ids in by_place.items() if place not in SKIPPED_PLACES]
    places = kept[:limit] if limit else kept
    total = 0
    for jurisdiction_ocdid, record_ids in places:
        live = await live_record_ids(jurisdiction_ocdid, record_ids)
        if not live:
            continue
        print(f"{jurisdiction_ocdid}: {len(live)} records")
        total += len(live)
        if apply:
            await withdraw_and_rederive(jurisdiction_ocdid, live)
    action = "withdrew" if apply else "would withdraw"
    print(f"\n{action} {total} records across {len(places)} places")
    if not apply:
        print("Dry run. Re-run with --apply to write.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    asyncio.run(main(apply=args.apply, limit=args.limit))
