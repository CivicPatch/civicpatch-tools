from datetime import datetime, timezone

import pytest
from shared.schemas import Role, RoleConfig, RoleStatus
from shared.utils.taxonomy import build_taxonomy

from core.display_rows import display_rows
from core.projection.facts import Claim, ClaimKind, EntityType, Facts, PostKey
from core.projection.jurisdiction_context import JurisdictionContext
from core.projection.membership_details import MembershipSource
from core.projection.people import Membership, Person
from core.projection.post_labels import POST_LABEL_FIELD
from core.projection.roster import roster_of

_T = datetime(2026, 1, 1, tzinfo=timezone.utc)
_JURISDICTION = "ocd-jurisdiction/country:us/state:tx/place:alpha/government"
_BASE = "ocd-division/country:us/state:tx/place:alpha"
_MAYOR = PostKey(organization_id="org-1", role_id="mayor", division_ocdid=_BASE)

TAXONOMY = build_taxonomy(
    RoleConfig(
        roles=[
            Role(
                id="mayor",
                label="Mayor",
                status=RoleStatus.ACTIVE,
                aliases=[],
                priority=10,
                is_unique=False,
            )
        ]
    )
)
_CONTEXT = JurisdictionContext(jurisdiction_ocdid=_JURISDICTION, taxonomy=TAXONOMY, organization_role_labels={}, organization_names={})


def _membership(**overrides) -> Membership:
    return Membership(
        post=_MAYOR,
        opened_at=_T,
        sources=(MembershipSource(note="Mayor", url="https://example.gov/council"),),
        **overrides,
    )


@pytest.mark.unit
def test_a_person_row_carries_the_columns_the_card_reads():
    person = Person(
        id="p1",
        name="Ann Lee",
        phones=("555-0100",),
        memberships=(_membership(label="Interim", start_date="2020-01-01"),),
    )

    [row] = display_rows(roster_of((person,), Facts(), _CONTEXT), _JURISDICTION, TAXONOMY)

    assert row["id"] == "p1"
    assert row["name"] == "Ann Lee"
    assert row["phones"] == ["555-0100"]
    assert row["jurisdiction_ocdid"] == _JURISDICTION
    assert row["start_date"] == "2020-01-01"
    assert row["division_ocdid"] == _BASE
    assert row["labels"] == ["Mayor"]


@pytest.mark.unit
def test_a_membership_row_carries_its_post_and_role_labels():
    person = Person(id="p1", name="Ann Lee", memberships=(_membership(label="Interim"),))

    [row] = display_rows(roster_of((person,), Facts(), _CONTEXT), _JURISDICTION, TAXONOMY)
    [membership] = row["memberships"]

    assert membership["post_id"] == _MAYOR.post_id
    assert membership["organization_id"] == "org-1"
    assert membership["role_id"] == "mayor"
    assert membership["role_label"] == "Mayor"
    assert membership["post_label"] == "Mayor"
    assert membership["label"] == "Interim"
    assert membership["source_labels"] == ["Mayor"]
    assert membership["source_urls"] == ["https://example.gov/council"]


@pytest.mark.unit
def test_a_person_with_no_membership_has_no_tenure_fields():
    person = Person(id="p1", name="Ann Lee")

    [row] = display_rows(roster_of((person,), Facts(), _CONTEXT), _JURISDICTION, TAXONOMY)

    assert row["memberships"] == []
    assert row["start_date"] is None
    assert row["division_ocdid"] is None


@pytest.mark.unit
def test_memberships_come_out_in_the_order_the_query_used_to_return_them():
    """`PERSON_MEMBERSHIPS` ordered by role, then division, then post id. The fold orders by
    post id alone, a uuid5 hash, and the card renders these in order."""
    council = PostKey(
        organization_id="org-1",
        role_id="council-member",
        division_ocdid=f"{_BASE}/council_district:2",
    )
    person = Person(
        id="p1",
        name="Ann Lee",
        memberships=(
            _membership(),
            Membership(
                post=council,
                opened_at=_T,
                sources=(MembershipSource(note="Council Member", url=None),),
            ),
        ),
    )

    rows = display_rows(roster_of((person,), Facts(), _CONTEXT), _JURISDICTION, TAXONOMY)

    assert [membership["role_id"] for membership in rows[0]["memberships"]] == [
        "council-member",
        "mayor",
    ]


@pytest.mark.unit
def test_people_come_out_in_the_order_the_card_reads_them():
    """By name, as `get_roster` returned them. The fold has no opinion about order, and the
    review card renders these in sequence — a departing person past the second collapses to a
    chip, so which one that is depends on this."""
    rows = display_rows(
        roster_of((
                Person(id="p2", name="Zoe Vance"),
                Person(id="p1", name="Ann Lee"),
            ), Facts(), _CONTEXT),
        _JURISDICTION,
        TAXONOMY,
    )

    assert [row["name"] for row in rows] == ["Ann Lee", "Zoe Vance"]


def _named(post: PostKey, label: str) -> Facts:
    return Facts(
        claims=(
            Claim(
                id="c1",
                changeset_id="cs1",
                created_at=_T,
                entity_type=EntityType.POST,
                entity_id=post.post_id,
                field_path=POST_LABEL_FIELD,
                kind=ClaimKind.ACCEPT,
                value=label,
            ),
        )
    )


@pytest.mark.unit
def test_a_post_shows_the_name_a_human_gave_it():
    person = Person(id="p1", name="Ann Lee", memberships=(_membership(),))

    [row] = display_rows(roster_of((person,), _named(_MAYOR, "Position 8"), _CONTEXT), _JURISDICTION, TAXONOMY)

    assert row["memberships"][0]["post_label"] == "Position 8"


@pytest.mark.unit
def test_a_post_nobody_named_keeps_the_derived_label():
    person = Person(id="p1", name="Ann Lee", memberships=(_membership(),))
    other = PostKey(organization_id="org-1", role_id="council-member", division_ocdid=_BASE)

    [row] = display_rows(roster_of((person,), _named(other, "Position 8"), _CONTEXT), _JURISDICTION, TAXONOMY)

    assert row["memberships"][0]["post_label"] == "Mayor"
