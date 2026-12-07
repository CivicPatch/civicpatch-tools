"""How far each organization's roster is along, when a jurisdiction has several. Pure."""

from collections import Counter
from typing import List

from ....schemas import (
    ExpectedMembership,
    OrganizationShortfall,
    OrganizationProgress,
    PeopleByName,
    PersonSourceRecord,
)
from ....utils.link_discovery import has_role_and_contact_info
from ....utils.organization_terms import as_tokens, organization_phrases
from shared.schemas import KnownOrganization
from shared.utils.label_parser import parse_label
from shared.utils.taxonomy import Taxonomy


def required_to_be_done(required: int) -> int:
    """Every known member of a small organization, about 80% of a large one — someone we hold can
    have left since, and no page will list them. A one-member Office of the Mayor needs its one."""
    return max(1, required - required // 5)


def is_done(organization: OrganizationProgress) -> bool:
    return organization.found >= required_to_be_done(organization.required)


def organizations_progress(
    organizations: List[KnownOrganization],
    memberships: List[ExpectedMembership],
    records: PeopleByName,
    taxonomy: Taxonomy,
) -> List[OrganizationProgress]:
    """Nothing for a single organization: its progress stays the jurisdiction-wide count."""
    if len(organizations) < 2:
        return []
    complete = _complete(records, taxonomy)
    return [
        OrganizationProgress(
            organization_id=organization.id,
            required=len(_held_in(organization, memberships)),
            found=len(_found_in(organization, complete)),
        )
        for organization in organizations
    ]


def organization_needs(
    organizations: List[KnownOrganization],
    memberships: List[ExpectedMembership],
    records: PeopleByName,
    taxonomy: Taxonomy,
) -> List[OrganizationShortfall]:
    """Every organization, a single one included: its missing posts still steer the crawl."""
    complete = _complete(records, taxonomy)
    return [
        _organization_need(organization, memberships, _found_in(organization, complete), taxonomy)
        for organization in organizations
    ]


def _complete(records: PeopleByName, taxonomy: Taxonomy) -> List[List[PersonSourceRecord]]:
    return [group for group in records.values() if has_role_and_contact_info(taxonomy, group)]


def _held_in(
    organization: KnownOrganization, memberships: List[ExpectedMembership]
) -> List[ExpectedMembership]:
    return [membership for membership in memberships if membership.organization_id == organization.id]


def _found_in(
    organization: KnownOrganization, groups: List[List[PersonSourceRecord]]
) -> List[List[PersonSourceRecord]]:
    return [
        group
        for group in groups
        if any(record.organization_id == organization.id for record in group)
    ]


def _organization_need(
    organization: KnownOrganization,
    memberships: List[ExpectedMembership],
    found: List[List[PersonSourceRecord]],
    taxonomy: Taxonomy,
) -> OrganizationShortfall:
    held = _held_in(organization, memberships)
    target = required_to_be_done(len(held))
    shortfall = max(0, target - len(found)) / target
    missing = _missing_phrases(held, found, taxonomy)
    if shortfall:
        missing = missing + organization_phrases([organization])
    return OrganizationShortfall(
        organization_id=organization.id,
        shortfall=shortfall,
        # A cold start has no posts and a generic name, so what it expects is its only wording.
        terms=as_tokens(
            organization_phrases([organization])
            + [phrase for membership in held for phrase in _membership_phrases(membership)]
        ),
        missing_terms=as_tokens(missing),
    )


def _membership_phrases(membership: ExpectedMembership) -> List[str]:
    return [
        phrase
        for phrase in (membership.role_label, membership.division, *membership.designations)
        if phrase
    ]


def _missing_phrases(
    held: List[ExpectedMembership], found: List[List[PersonSourceRecord]], taxonomy: Taxonomy
) -> List[str]:
    """A role with its divisions and designations, when fewer people were found in it than hold
    it. Per role, not per post: as tokens, "District 3" and "District 7" are the same words."""
    found_by_role: Counter[str] = Counter(
        taxonomy.role_ids[role]
        for group in found
        for role in {parse_label(record.label, taxonomy).role for record in group if record.label}
        if role
    )
    held_by_role = Counter(membership.role_id for membership in held)
    return [
        phrase
        for membership in held
        if found_by_role[membership.role_id] < held_by_role[membership.role_id]
        for phrase in _membership_phrases(membership)
    ]
