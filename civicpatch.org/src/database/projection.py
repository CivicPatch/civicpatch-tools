"""The one writer of the projection.

Every row a publish puts in `people` and `memberships` is written from
here and nowhere else, so what "publishing a roster" changes is one place to read. Each publish
rebuilds the jurisdiction from its facts: people upserted and anyone else removed, memberships
deleted and re-inserted.

`tests/unit/database/test_one_writer.py` holds the boundary. The writes still outside it are
each named there with the step that deletes them.
"""

import json
import logging
import time
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timezone

import environment
import lib.buckets as buckets
from core.projection.as_of import facts_as_of, snapshot_times
from core.projection.canonical_ids import with_merges, without_merges
from core.projection.facts import Facts, PostKey
from core.projection.jurisdiction_context import JurisdictionContext
from core.projection.membership_details import MembershipSource
from core.projection.membership_history import MembershipRow, membership_history
from core.projection.people import Membership, Person
from core.membership_label import post_label
from core.projection.post_labels import Post, derive_posts
from core.projection.roster import (
    Roster,
    derive_roster,
    unpublished_images,
    with_published_images,
)
from database import divisions, organizations, post_claims, posts
from database.activity import record_change
from database.database import get_pool
from database.facts import load_facts
from database.roles import get_taxonomy_for
from schemas.activity import Change
from schemas.claims import EntityType
from shared.utils.membership_ids import membership_id
from shared.utils.statuses import ActivityType
from shared.utils.taxonomy import Taxonomy

logger = logging.getLogger(__name__)

_PERSON_COLUMNS = (
    "name",
    "other_names",
    "phones",
    "emails",
    "urls",
    "source_urls",
    "image",
    "cdn_image",
)
_LIST_COLUMNS = frozenset({"other_names", "phones", "emails", "urls", "source_urls"})

# One statement, so the writers cannot quietly stop agreeing. No `status`: whether somebody is
# on the roster is `IS_ON_THE_ROSTER`, asked of memberships.
# `updated_at` is stamped here, not carried by the caller, so no writer can put a stale value
# back. The WHERE is why it stays meaningful: `DO UPDATE` fires on every conflict whether or not
# anything differs, so without it a republish of an unchanged roster would move every person's
# `updated_at` and diff the published file for nothing.
PERSON_UPSERT = f"""
    INSERT INTO people (id, jurisdiction_ocdid, updated_at, {", ".join(_PERSON_COLUMNS)})
    VALUES (%(id)s, %(jurisdiction_ocdid)s, now(),
            {", ".join(f"%({column})s" for column in _PERSON_COLUMNS)})
    ON CONFLICT (id) DO UPDATE
       SET updated_at = now(),
           {", ".join(f"{column} = EXCLUDED.{column}" for column in _PERSON_COLUMNS)}
     WHERE ({", ".join(f"people.{column}" for column in _PERSON_COLUMNS)})
        IS DISTINCT FROM
           ({", ".join(f"EXCLUDED.{column}" for column in _PERSON_COLUMNS)})
"""


def person_upsert_params(people: list[dict]) -> list[dict]:
    """A roster's dicts as rows for `PERSON_UPSERT`.

    One caller now — `publish_changeset`. It also shaped the people files `od_sync` read back,
    until that read-back was removed.
    """
    return [
        {
            "id": person.get("id"),
            "jurisdiction_ocdid": person.get("jurisdiction_ocdid"),
            **{
                column: (person.get(column) or [])
                if column in _LIST_COLUMNS
                else person.get(column)
                for column in _PERSON_COLUMNS
            },
        }
        for person in people
    ]


def person_rows(people: Iterable[Person], jurisdiction_ocdid: str) -> list[dict]:
    return person_upsert_params(
        [
            {
                "id": person.id,
                "jurisdiction_ocdid": jurisdiction_ocdid,
                **{
                    column: list(value) if column in _LIST_COLUMNS else value
                    for column, value in person.model_dump().items()
                    if column in _PERSON_COLUMNS
                },
            }
            for person in people
        ]
    )


# One publish per jurisdiction at a time: the rebuild deletes and re-inserts, and two at once
# would each insert the other's rows. Transaction-scoped, so a failed publish releases it.
_LOCK_JURISDICTION = "SELECT pg_advisory_xact_lock(hashtext(%s))"

_DELETE_MEMBERSHIPS = """
    DELETE FROM memberships m USING posts p
    WHERE m.post_id = p.id AND p.jurisdiction_ocdid = %s
"""

# After the membership delete, so no row still points at a person it removes.
_DELETE_PEOPLE_NOT_DERIVED = """
    DELETE FROM people WHERE jurisdiction_ocdid = %s AND id <> ALL(%s::uuid[])
"""

_SET_POST_ROLE_LABEL = """
    UPDATE posts SET role_label = %s WHERE id = %s
"""

_PUBLISHED_AT = """
    SELECT id::text, published_at FROM changesets
    WHERE id::text = ANY(%s) AND published_at IS NOT NULL
"""

# `organization_id` is the post's, joined here rather than carried: a membership cannot
# disagree with its post about which organization it is in.
_INSERT_MEMBERSHIP = """
    INSERT INTO memberships
        (id, post_id, organization_id, person_id, label, start_date, end_date,
         opened_at, closed_at, sources)
    SELECT %(id)s, p.id, p.organization_id, %(person_id)s, %(label)s, %(start_date)s,
           %(end_date)s, %(opened_at)s, %(closed_at)s, %(sources)s::jsonb
    FROM posts p WHERE p.id = %(post_id)s
"""


async def _ensure_posts(
    cur, jurisdiction_ocdid: str, keys: Sequence[PostKey], labels: Mapping[str, str], changeset_id: str | None
) -> None:
    """Mint the posts the roster names that do not exist yet, logging each mint."""
    for key in keys:
        await divisions.find_or_create(cur, key.division_ocdid, jurisdiction_ocdid)
        minted = await posts.create_if_absent(
            cur,
            jurisdiction_ocdid,
            key.organization_id,
            key.role_id,
            key.division_ocdid,
            labels[key.post_id],
        )
        if minted:
            await record_change(
                cur,
                ActivityType.ADD_POST,
                None,
                jurisdiction_ocdid,
                Change(
                    entity_type=EntityType.POST, entity_id=minted, subject=key.role_id
                ),
                changeset_id=changeset_id,
            )


async def _taxonomy(jurisdiction_ocdid: str, taxonomy: Taxonomy | None) -> Taxonomy:
    if taxonomy is not None:
        return taxonomy
    return await get_taxonomy_for(jurisdiction_ocdid)


async def jurisdiction_context(cur, jurisdiction_ocdid: str, taxonomy: Taxonomy) -> JurisdictionContext:
    role_labels = await organizations.role_labels(cur, jurisdiction_ocdid, taxonomy)
    return JurisdictionContext(
        jurisdiction_ocdid=jurisdiction_ocdid,
        taxonomy=taxonomy,
        organization_role_labels=role_labels,
        organization_names=await organizations.names_by_id_without_officers(cur, jurisdiction_ocdid),
    )


async def jurisdiction_context_for(jurisdiction_ocdid: str, taxonomy: Taxonomy) -> JurisdictionContext:
    """`jurisdiction_context` on its own connection, for callers outside a transaction."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        return await jurisdiction_context(cur, jurisdiction_ocdid, taxonomy)


def _fold(
    facts: Facts,
    context: JurisdictionContext,
    including_changeset_id: str | None,
) -> Roster:
    return with_published_images(
        derive_roster(facts, context),
        buckets.ARTIFACTS,
        environment.get_env_vars()["FRIENDLY_STORAGE_HOST"],
        unpublished_images(facts, including_changeset_id),
    )


async def derived_roster(
    cur,
    jurisdiction_ocdid: str,
    *,
    including: str | None = None,
    as_of: datetime | None = None,
    taxonomy: Taxonomy | None = None,
    merged_into: Mapping[str, str] | None = None,
) -> Roster:
    """The roster this jurisdiction's facts derive. Nothing is written.

    `including` reads one unpublished changeset as though it had published, which is what a
    proposed roster is (R3): the same fold answers what is live and what a review would make
    live, so a preview cannot disagree with its own outcome. `taxonomy` is for a caller folding
    several changesets of one jurisdiction, which builds it once; the baseline and proposed
    folds of a review also share one `as_of`, so a claim filed between them cannot land on one
    side only.
    """
    roster, _facts = await derived_roster_and_facts(
        cur,
        jurisdiction_ocdid,
        including=including,
        as_of=as_of,
        taxonomy=taxonomy,
        merged_into=merged_into,
    )
    return roster


async def derived_roster_and_facts(
    cur,
    jurisdiction_ocdid: str,
    *,
    including: str | None = None,
    as_of: datetime | None = None,
    taxonomy: Taxonomy | None = None,
    merged_into: Mapping[str, str] | None = None,
) -> tuple[Roster, Facts]:
    """`derived_roster` plus the facts it folded, for a caller that needs both from one load.

    The card's lock disclosure does: the roster resolves each field, and the same facts answer
    what the records alone say, which is what the lock discloses beside it.
    """
    cutoff = as_of or datetime.now(timezone.utc)
    facts = await load_facts(cur, jurisdiction_ocdid, cutoff, including)
    if merged_into:
        facts = with_merges(facts, merged_into, cutoff)
    context = await jurisdiction_context(cur, jurisdiction_ocdid, await _taxonomy(jurisdiction_ocdid, taxonomy))
    return _fold(facts, context, including), facts


async def base_identities(cur, jurisdiction_ocdid: str, taxonomy: Taxonomy) -> Roster:
    """Everyone the facts name, merges left apart, on or off the roster. The matcher's pool."""
    facts = await load_facts(cur, jurisdiction_ocdid, datetime.now(timezone.utc))
    return _fold(without_merges(facts), await jurisdiction_context(cur, jurisdiction_ocdid, taxonomy), None)


async def rebuild_from_facts(
    cur, jurisdiction_ocdid: str, changeset_id: str | None = None
) -> int:
    """The roster every live fact derives, written over the jurisdiction's projection.

    Call it after whatever made a fact true is published, so the fold can see it. Returns the
    number of people written.
    """
    taxonomy = await _taxonomy(jurisdiction_ocdid, None)
    context = await jurisdiction_context(cur, jurisdiction_ocdid, taxonomy)
    facts = await load_facts(cur, jurisdiction_ocdid, datetime.now(timezone.utc))
    roster = _fold(facts, context, None)
    history = await _history(cur, facts, context)
    # From the fold's memberships, not the raw records: a split moves a record to a person whose
    # labels then parse alone, into a post the records as stored never name.
    keys = sorted({row.membership.post for row in history}, key=lambda key: key.post_id)
    held = [row.membership for row in history]
    labels = {post.key.post_id: post.role_label for post in derive_posts(held, facts, context)}
    await rebuild(cur, jurisdiction_ocdid, roster, history, keys, labels, changeset_id)
    return len(roster.people)


async def _history(cur, facts: Facts, context: JurisdictionContext) -> list[MembershipRow]:
    """Every membership row the facts imply: one fold per moment they changed, diffed. Loaded once and cut
    in Python, so it costs folds, not queries."""
    changeset_ids = sorted(
        {record.changeset_id for record in facts.records}
        | {
            claim.changeset_id
            for claim in (*facts.claims, *facts.withdraws)
            if claim.changeset_id
        }
    )
    await cur.execute(_PUBLISHED_AT, (changeset_ids,))
    published_at = {row[0]: row[1] for row in await cur.fetchall()}
    times = snapshot_times(facts, published_at)
    if not times:
        return []
    started = time.perf_counter()
    snapshots = [
        (stamp, derive_roster(facts_as_of(facts, published_at, cut), context))
        for cut, stamp in times
    ]
    history = membership_history(snapshots)
    elapsed_ms = round((time.perf_counter() - started) * 1000)
    logger.info(
        f"membership history {context.jurisdiction_ocdid}: {len(snapshots)} folds, {elapsed_ms}ms"
    )
    return history


async def rebuild(
    cur,
    jurisdiction_ocdid: str,
    roster: Roster,
    history: Sequence[MembershipRow],
    keys: Sequence[PostKey],
    labels: Mapping[str, str],
    changeset_id: str | None = None,
) -> None:
    """Replace the jurisdiction's projection: every person in `roster` upserted and nobody else
    kept, and every membership row, open or closed, deleted and re-inserted from `history`.
    `labels` names each post, by its id."""
    await cur.execute(_LOCK_JURISDICTION, (jurisdiction_ocdid,))
    await _ensure_posts(cur, jurisdiction_ocdid, keys, labels, changeset_id)
    await cur.executemany(_SET_POST_ROLE_LABEL, [(label, post_id) for post_id, label in labels.items()])
    people = person_rows(roster.people, jurisdiction_ocdid)
    if people:
        await cur.executemany(PERSON_UPSERT, people)
    await cur.execute(_DELETE_MEMBERSHIPS, (jurisdiction_ocdid,))
    await cur.execute(
        _DELETE_PEOPLE_NOT_DERIVED,
        (jurisdiction_ocdid, [person.id for person in roster.people]),
    )
    memberships = membership_rows(history)
    if memberships:
        await cur.executemany(_INSERT_MEMBERSHIP, memberships)


def membership_rows(history: Iterable[MembershipRow]) -> list[dict]:
    return [
        {
            "id": membership_id(row.person_id, row.membership.post.post_id),
            "person_id": row.person_id,
            "post_id": row.membership.post.post_id,
            "label": row.membership.label,
            "start_date": row.membership.start_date,
            "end_date": row.membership.end_date,
            "opened_at": row.opened_at,
            "closed_at": row.closed_at,
            "sources": json.dumps(
                [source.model_dump() for source in row.membership.sources]
            ),
        }
        for row in history
    ]


# The stored projection as a `Roster`, the stored side of the projection diff. Read-only.
_JURISDICTIONS_WITH_A_ROSTER = """
    SELECT DISTINCT p.jurisdiction_ocdid
    FROM memberships m JOIN posts p ON p.id = m.post_id
    WHERE m.closed_at IS NULL
    ORDER BY p.jurisdiction_ocdid
"""

_STORED_PEOPLE = """
    SELECT id::text, name, other_names, phones, emails, urls, source_urls, image, cdn_image
    FROM people WHERE jurisdiction_ocdid = %s
"""

_STORED_HELD_POSTS = """
    SELECT DISTINCT p.id::text, p.organization_id::text, p.role_id, p.division_ocdid, p.role_label
    FROM memberships m JOIN posts p ON p.id = m.post_id
    WHERE p.jurisdiction_ocdid = %s AND m.closed_at IS NULL
"""

_STORED_OPEN_MEMBERSHIPS = """
    SELECT m.person_id::text, p.organization_id::text, p.role_id, p.division_ocdid, m.label,
           m.start_date, m.end_date, m.opened_at, m.sources
    FROM memberships m JOIN posts p ON p.id = m.post_id
    WHERE p.jurisdiction_ocdid = %s AND m.closed_at IS NULL
"""


async def jurisdictions_with_a_roster(cur) -> list[str]:
    await cur.execute(_JURISDICTIONS_WITH_A_ROSTER)
    return [row[0] for row in await cur.fetchall()]


def _stored_membership(row) -> Membership:
    (
        _,
        organization_id,
        role_id,
        division_ocdid,
        label,
        start_date,
        end_date,
        opened_at,
        sources,
    ) = row
    return Membership(
        post=PostKey(
            organization_id=organization_id,
            role_id=role_id,
            division_ocdid=division_ocdid,
        ),
        opened_at=opened_at,
        label=label,
        start_date=start_date,
        end_date=end_date,
        sources=tuple(MembershipSource(**source) for source in sources),
    )


async def _stored_posts(cur, jurisdiction_ocdid: str) -> tuple[Post, ...]:
    await cur.execute(_STORED_HELD_POSTS, (jurisdiction_ocdid,))
    rows = await cur.fetchall()
    claimed = await post_claims.claimed_labels(cur, [row[0] for row in rows])
    return tuple(
        Post(
            key=PostKey(organization_id=organization_id, role_id=role_id, division_ocdid=division_ocdid),
            role_label=role_label,
            label=post_label(role_label, division_ocdid, claimed.get(post_id)),
        )
        for post_id, organization_id, role_id, division_ocdid, role_label in sorted(rows)
    )


async def stored_roster(cur, jurisdiction_ocdid: str) -> Roster:
    await cur.execute(_STORED_OPEN_MEMBERSHIPS, (jurisdiction_ocdid,))
    memberships: dict[str, list[Membership]] = {}
    for row in await cur.fetchall():
        memberships.setdefault(row[0], []).append(_stored_membership(row))

    held_posts = await _stored_posts(cur, jurisdiction_ocdid)
    await cur.execute(_STORED_PEOPLE, (jurisdiction_ocdid,))
    return Roster(
        posts=held_posts,
        people=tuple(
            Person(
                id=row[0],
                name=row[1],
                other_names=tuple(row[2] or ()),
                phones=tuple(row[3] or ()),
                emails=tuple(row[4] or ()),
                urls=tuple(row[5] or ()),
                source_urls=tuple(row[6] or ()),
                image=row[7],
                cdn_image=row[8],
                memberships=tuple(
                    sorted(memberships.get(row[0], ()), key=lambda m: m.post.post_id)
                ),
            )
            for row in sorted(await cur.fetchall())
        )
    )
