"""What each post is called: what its newest holder's page called the role, else what its
organization calls it, else the role's own label, and a reviewer's name over all three. Pure.
A page's words that name the organization ("Council") or are the bare role label ("Member") say
nothing of the role, and a bare member post reads as its organization's ("City Council Member")."""

from collections.abc import Iterable, Mapping

from pydantic import BaseModel
from shared.utils.taxonomy import MEMBER_ROLE_ID, UNMATCHED_ROLE_LABEL, Taxonomy, lookup_key

from core.membership_label import post_label
from core.projection.facts import ClaimKind, EntityType, Facts, PostKey
from core.projection.jurisdiction_context import JurisdictionContext
from core.projection.membership_details import RoleWords
from core.projection.people import Membership

POST_LABEL_FIELD = "label"


class Post(BaseModel, frozen=True):
    key: PostKey
    # Popolo post `role`: the role as its newest holder's page writes it, else as this place names it.
    role_label: str
    # Popolo post `label`: a reviewer's name for the post, else `role_label` and its division.
    label: str


def post_role_label(
    post: PostKey,
    organization_labels: Mapping[str, Mapping[str, str]],
    organization_names: Mapping[str, str],
    taxonomy: Taxonomy,
) -> str:
    """`organization_labels` is each organization's role id -> label, and `organization_names` its
    name, by its id. The `unmatched` placeholder is the one role no config file holds."""
    label = (
        organization_labels.get(post.organization_id, {}).get(post.role_id)
        or taxonomy.role_labels.get(post.role_id)
        or UNMATCHED_ROLE_LABEL
    )
    organization_name = organization_names.get(post.organization_id)
    if organization_name and _is_bare_member(label, post, taxonomy):
        return f"{organization_name} {label}"
    return label


def _role_label(post: PostKey, page_words: RoleWords | None, context: JurisdictionContext) -> str:
    fallback = post_role_label(post, context.organization_role_labels, context.organization_names, context.taxonomy)
    if page_words is None or _is_bare_member(page_words.text, post, context.taxonomy):
        return fallback
    organization_name = context.organization_names.get(post.organization_id)
    if organization_name and _names_the_organization(page_words.text, organization_name):
        return fallback
    return page_words.text


def _is_bare_member(text: str, post: PostKey, taxonomy: Taxonomy) -> bool:
    return post.role_id == MEMBER_ROLE_ID and _squashed(text) == _squashed(taxonomy.role_labels.get(post.role_id, ""))


def _names_the_organization(words: str, organization_name: str) -> bool:
    """Some run of the name's whole words, however spaced: "Council" of "City Council", "Selectboard"
    of "Select Board", but not "Commissioner" of "Board of Commissioners"."""
    target = _squashed(words)
    name = lookup_key(organization_name).split()
    for start in range(len(name)):
        run = ""
        for word in name[start:]:
            run += word
            if run == target:
                return True
    return False


def _squashed(text: str) -> str:
    return lookup_key(text).replace(" ", "")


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


def _newest_words(memberships: Iterable[Membership]) -> dict[str, RoleWords]:
    """Each post's newest holder's words for its role, by post id."""
    newest: dict[str, RoleWords] = {}
    for membership in memberships:
        words = membership.role_words
        current = newest.get(membership.post.post_id)
        if words is not None and (current is None or words.read_at > current.read_at):
            newest[membership.post.post_id] = words
    return newest


def derive_posts(
    memberships: Iterable[Membership], facts: Facts, context: JurisdictionContext
) -> tuple[Post, ...]:
    """Every post `memberships` hold. `facts` are live, with post merges applied, so a claim names
    the post it now reads as."""
    held = list(memberships)
    claimed = _claimed_labels(facts)
    words = _newest_words(held)
    posts = []
    for key in sorted({membership.post for membership in held}, key=lambda key: key.post_id):
        role_label = _role_label(key, words.get(key.post_id), context)
        posts.append(Post(key=key, role_label=role_label, label=post_label(role_label, key.division_ocdid, claimed.get(key.post_id))))
    return tuple(posts)
