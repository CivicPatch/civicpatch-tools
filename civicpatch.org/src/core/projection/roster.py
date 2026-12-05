"""The fold: every fact about one jurisdiction, in; the people it publishes, out.

Each step is a resolver with its own module and tests; this only chains them:

    live_facts → with_person_ids → with_inherited_blanks → with_post_merges → canonical_ids → one cluster per canonical id → without_stale_claims → derive_person
"""

from pydantic import BaseModel

from core.images import published_image_url
from core.projection.canonical_ids import SAME_AS, canonical_ids
from core.projection.facts import ClaimKind, EntityType, Facts
from core.projection.jurisdiction_context import JurisdictionContext
from core.projection.field_value import NAME, overridden_source_values
from core.projection.live_facts import live_facts
from core.projection.partial_records import with_inherited_blanks
from core.projection.people import Person, derive_person
from core.projection.person_ids import with_person_ids
from core.projection.post_labels import Post, derive_posts
from core.projection.post_merges import with_post_merges
from core.projection.stale_claims import without_stale_claims


class Roster(BaseModel, frozen=True):
    people: tuple[Person, ...]
    # Every post a membership here holds, by id: what readers call a post, so none names it alone.
    posts: tuple[Post, ...]

    def post_labels(self) -> dict[str, str]:
        return {post.key.post_id: post.label for post in self.posts}


def derive_roster(facts: Facts, context: JurisdictionContext) -> Roster:
    """`facts` is what the loader returned: published, cut at as-of, withdraws not yet applied.

    People come back sorted by id so two rebuilds of the same facts agree (R6).
    """

    live = with_post_merges(
        with_inherited_blanks(with_person_ids(live_facts(facts))),
        context,
    )
    clusters = person_clusters(live)
    people = [
        derive_person(
            root_id,
            clusters[root_id],
            without_stale_claims(clusters[root_id], live),
            context,
        )
        for root_id in sorted(clusters.keys())
    ]
    return roster_of(tuple(people), live, context)


def roster_of(people: tuple[Person, ...], facts: Facts, context: JurisdictionContext) -> Roster:
    """These people, with every post they hold named from `facts` (live, post merges applied)."""
    memberships = [membership for person in people for membership in person.memberships]
    return Roster(people=people, posts=derive_posts(memberships, facts, context))


def person_clusters(live: Facts) -> dict[str, set[str]]:
    same_as = [
        claim
        for claim in live.claims
        if claim.entity_type == EntityType.PERSON and claim.field_path == SAME_AS
    ]
    canonical = canonical_ids(same_as)
    named = [record.person_id for record in live.records] + [
        claim.entity_id
        for claim in live.claims
        if claim.entity_type == EntityType.PERSON
        and claim.field_path == NAME
        and claim.kind == ClaimKind.ACCEPT
    ]
    clusters: dict[str, set[str]] = {}
    for person_id in named:
        root_id = canonical.get(person_id) or person_id
        clusters.setdefault(root_id, {root_id}).add(person_id)
    return clusters


def overridden_page_values(facts: Facts) -> dict[str, dict[str, object]]:
    """Per person, what the page says where a claim overrode it — the card's lock disclosure."""
    live = with_person_ids(live_facts(facts))
    overridden = {
        root_id: overridden_source_values(members, live)
        for root_id, members in person_clusters(live).items()
    }
    return {person_id: values for person_id, values in overridden.items() if values}


def _served_image(
    cdn_image: str | None,
    unpublished: frozenset[str],
    artifacts_bucket: str,
    friendly_storage_host: str,
) -> str | None:
    if cdn_image in unpublished:
        return cdn_image
    return published_image_url(cdn_image, artifacts_bucket, friendly_storage_host)


def with_published_images(
    roster: Roster,
    artifacts_bucket: str,
    friendly_storage_host: str,
    unpublished: frozenset[str],
) -> Roster:
    return roster.model_copy(
        update={"people": tuple(
            person.model_copy(
                update={
                    "cdn_image": _served_image(
                        person.cdn_image,
                        unpublished,
                        artifacts_bucket,
                        friendly_storage_host,
                    )
                }
            )
            for person in roster.people
        )}
    )


def unpublished_images(
    facts: Facts, including_changeset_id: str | None
) -> frozenset[str]:
    return frozenset(
        [
            r.cdn_image
            for r in facts.records
            if r.changeset_id == including_changeset_id and r.cdn_image
        ]
    )
