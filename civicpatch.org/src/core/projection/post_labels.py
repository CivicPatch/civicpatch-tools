"""What each post is called: what its organization calls the role, else the role's own label, and
a reviewer's name over both. The page's wording stays with each person, in their membership's
sources. Pure."""

from collections.abc import Iterable, Mapping

from pydantic import BaseModel
from shared.utils.taxonomy import UNMATCHED_ROLE_LABEL, Taxonomy

from core.membership_label import post_label
from core.projection.facts import ClaimKind, EntityType, Facts, PostKey
from core.projection.jurisdiction_context import JurisdictionContext

POST_LABEL_FIELD = "label"


class Post(BaseModel, frozen=True):
    key: PostKey
    # Popolo post `role`: the role as this place names it ("Selectperson").
    role_label: str
    # Popolo post `label`: a reviewer's name for the post, else `role_label` and its division.
    label: str


def post_role_label(
    post: PostKey, organization_labels: Mapping[str, Mapping[str, str]], taxonomy: Taxonomy
) -> str:
    """`organization_labels` is each organization's role id -> label, by its id. The `unmatched`
    placeholder is the one role no config file holds."""
    return (
        organization_labels.get(post.organization_id, {}).get(post.role_id)
        or taxonomy.role_labels.get(post.role_id)
        or UNMATCHED_ROLE_LABEL
    )


def _claimed_labels(facts: Facts) -> dict[str, str]:
    """Each post's newest standing name from a reviewer, by post id."""
    named = sorted(
        (
            claim
            for claim in facts.claims
            if claim.entity_type == EntityType.POST
            and claim.field_path == POST_LABEL_FIELD
            and claim.kind == ClaimKind.ACCEPT
        ),
        key=lambda claim: claim.created_at,
    )
    return {claim.entity_id: str(claim.value or "") for claim in named}


def derive_posts(keys: Iterable[PostKey], facts: Facts, context: JurisdictionContext) -> tuple[Post, ...]:
    """`facts` are live, with post merges applied, so a claim names the post it now reads as."""
    claimed = _claimed_labels(facts)
    posts = []
    for key in sorted(set(keys), key=lambda key: key.post_id):
        role_label = post_role_label(key, context.organization_role_labels, context.taxonomy)
        posts.append(Post(key=key, role_label=role_label, label=post_label(role_label, key.division_ocdid, claimed.get(key.post_id))))
    return tuple(posts)
