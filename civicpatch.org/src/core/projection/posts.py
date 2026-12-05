"""Which post a person's records in one organization point at, and what else those labels
said while we were reading them.

A post is `(organization, role, division)`. One read of the labels answers both questions, so
`parse_labels` is the only place `derive_roles` runs for a membership.
"""

from collections.abc import Sequence

from shared.utils.taxonomy import UNMATCHED_ROLE_ID

from core.membership_label import MembershipLabel, render
from core.people_roles import DerivedRoles, derive_roles, holds_a_member_post, organization_post_role_id
from core.projection.facts import PostKey, SourceRecord, latest_first
from core.projection.jurisdiction_context import JurisdictionContext
from core.projection.membership_details import LabelDetails, MembershipRecords, RoleWords


def parse_labels(
    records: Sequence[SourceRecord], context: JurisdictionContext
) -> tuple[PostKey, LabelDetails]:
    """One batch's labels, read once: the post they put their person in, and everything else
    they said. Both answers come out of the same parse, which is why they are one call.

    A role the organization's members elect ("Vice Mayor", "Chair"), or an office with one holder
    named with a division ("Mayor District 5"), is held by a member: its post is the
    organization's own post role (`organization_post_role_id`) at the division the label names."""
    labels = list(
        dict.fromkeys(record.label for record in sorted(records, key=latest_first))
    )
    parsed = derive_roles(labels, context.jurisdiction_ocdid, context.taxonomy)
    ids_by_label = context.taxonomy.role_ids
    if holds_a_member_post(parsed, context.taxonomy):
        role_ids = list(context.organization_role_labels.get(records[0].organization_id, {}))
        winner_id = organization_post_role_id(role_ids, context.taxonomy)
    else:
        winner_id = ids_by_label.get(parsed.role) if parsed.role else None

    post = PostKey(
        organization_id=records[0].organization_id,
        role_id=winner_id or UNMATCHED_ROLE_ID,
        division_ocdid=parsed.division_ocdid,
    )
    designations = tuple(parsed.other_designations)
    # Beside a role too: "Council Member East" and "Commissioner of Police" keep what they say.
    unmatched_text = tuple(
        dict.fromkeys(
            term
            for part in parsed.parts
            for term in part.parsed.unmatched
        )
    )
    extra_role_labels = [
        label
        for label in parsed.roles
        if label in ids_by_label and ids_by_label[label] != winner_id
    ]
    details = LabelDetails(
        designations=designations,
        unmatched_text=unmatched_text,
        extra_roles=tuple(ids_by_label[label] for label in extra_role_labels),
        derived_membership_label=render(
            MembershipLabel(
                designations=list(designations),
                demoted_roles=extra_role_labels,
                meta_unmatched_text=list(unmatched_text),
            )
        )
        or None,
        role_words=_role_words(records, parsed, context.taxonomy.role_labels.get(post.role_id)),
    )
    return post, details


def _role_words(
    records: Sequence[SourceRecord], parsed: DerivedRoles, role_label: str | None
) -> RoleWords | None:
    """The newest record whose label has words for `role_label`, the post's role."""
    if role_label is None:
        return None
    parts = {part.label: part.parsed for part in parsed.parts}
    for record in sorted(records, key=latest_first, reverse=True):
        text = parts[record.label].role_words.get(role_label)
        if text:
            return RoleWords(text=text, read_at=record.created_at)
    return None


def post_keys(
    records: Sequence[SourceRecord], context: JurisdictionContext
) -> tuple[PostKey, ...]:
    """Distinct posts the records derive, batched per person as `records_by_post` does, sorted
    by `post_id` so rebuilds agree (R6)."""
    batches: dict[tuple[str, str, str], list[SourceRecord]] = {}
    for record in sorted(records, key=latest_first):
        batches.setdefault(
            (record.changeset_id, record.organization_id, record.person_id), []
        ).append(record)

    by_post_id: dict[str, PostKey] = {}
    for batch in batches.values():
        key, _ = parse_labels(batch, context)
        by_post_id[key.post_id] = key

    return tuple(sorted(by_post_id.values(), key=lambda post: post.post_id))


def records_by_post(
    records: Sequence[SourceRecord], context: JurisdictionContext
) -> dict[PostKey, MembershipRecords]:
    """One cluster's live records, bucketed by the post each one landed in, each bucket
    carrying the parse of the newest read that put them there.

    Parsing is per `(changeset, organization)`: the batches arrive oldest first, so the last
    one to land in a post is the one whose labels describe it. A designation the page stopped
    printing goes with the read that stopped printing it.
    """

    batches: dict[tuple[str, str], list[SourceRecord]] = {}
    for record in sorted(records, key=latest_first):
        bucket = (record.changeset_id, record.organization_id)
        batches.setdefault(bucket, []).append(record)

    by_post: dict[PostKey, MembershipRecords] = {}
    for batch in batches.values():
        post, details = parse_labels(batch, context)
        earlier_records = by_post[post].records if post in by_post else ()
        by_post[post] = MembershipRecords(
            records=(*earlier_records, *batch), details=details
        )
    return by_post
