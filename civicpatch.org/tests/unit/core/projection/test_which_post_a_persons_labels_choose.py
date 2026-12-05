"""Which post a person's labels choose (plan 2's 2.5, 2.6d, 2.7b): a role elected by voters wins
the post; a role the members elect ("Vice Mayor") or a one-holder office named with a division
("Mayor District 5") puts the person on the organization's own post role at that division (Member
unless it lists one other role its members don't elect); an appointed role keeps its own post.

Labels are the dry run's real ones (Alameda, Bakersfield, Antioch).
"""

from datetime import datetime, timedelta, timezone

import pytest
from shared.schemas import Role, RoleConfig, RoleStatus, SelectionMethod
from shared.utils.taxonomy import MEMBER_ROLE_ID, build_taxonomy

from core.projection.facts import Facts, PostKey, SourceRecord
from core.projection.posts import parse_labels, post_keys
from core.projection.jurisdiction_context import JurisdictionContext
from core.projection.roster import derive_roster

pytestmark = pytest.mark.unit

_T = datetime(2026, 1, 1, tzinfo=timezone.utc)
JURISDICTION = "ocd-jurisdiction/country:us/state:ca/place:alpha/government"
BASE = "ocd-division/country:us/state:ca/place:alpha"
COUNCIL = "council"


def _role(
    id_: str, label: str, priority: int, method: SelectionMethod, aliases: list[str] | None = None, is_unique: bool = False
) -> Role:
    return Role(
        id=id_,
        label=label,
        status=RoleStatus.ACTIVE,
        aliases=aliases or [],
        priority=priority,
        selection_method=method,
        is_unique=is_unique,
    )


TAXONOMY = build_taxonomy(
    RoleConfig(
        roles=[
            _role("mayor", "Mayor", 0, SelectionMethod.ELECTED_BY_VOTERS, is_unique=True),
            _role("vice-mayor", "Vice Mayor", 1, SelectionMethod.ELECTED_BY_MEMBERS),
            _role("mayor-pro-tempore", "Mayor Pro Tempore", 2, SelectionMethod.ELECTED_BY_MEMBERS, ["mayor pro tem"]),
            _role(MEMBER_ROLE_ID, "Member", 3, SelectionMethod.ELECTED_BY_VOTERS, ["Council Member", "Select Board Member", "Trustee"]),
            _role("city-manager", "City Manager", 4, SelectionMethod.APPOINTED),
            _role("deputy-mayor", "Deputy Mayor", 5, SelectionMethod.APPOINTED, is_unique=True),
        ]
    )
)


def _record(person_id: str, label: str) -> SourceRecord:
    return SourceRecord(
        id=f"{person_id}-{label}",
        changeset_id="c1",
        created_at=_T + timedelta(minutes=1),
        person_id=person_id,
        organization_id=COUNCIL,
        name=person_id,
        label=label,
        source_url="https://example.gov/council",
    )


def _post(role_id: str, division: str = BASE) -> PostKey:
    return PostKey(organization_id=COUNCIL, role_id=role_id, division_ocdid=division)


def _posts(*labels: str) -> set[PostKey]:
    return set(post_keys([_record(f"p{i}", label) for i, label in enumerate(labels)], JurisdictionContext(jurisdiction_ocdid=JURISDICTION, taxonomy=TAXONOMY, organization_role_labels={}, organization_names={})))


def test_a_label_naming_both_roles_is_on_the_post_elected_by_voters():
    assert _posts("Mayor Pro Tem, District 3 Council Member") == {_post(MEMBER_ROLE_ID, BASE + "/council_district:3")}


def test_the_role_elected_by_members_stays_on_the_membership():
    _, details = parse_labels([_record("p0", "Mayor Pro Tem, District 3 Council Member")], JurisdictionContext(jurisdiction_ocdid=JURISDICTION, taxonomy=TAXONOMY, organization_role_labels={}, organization_names={}))

    assert details.extra_roles == ("mayor-pro-tempore",)


def test_a_vice_mayor_is_a_member_at_the_division_the_label_names():
    assert _posts("Vice Mayor Ward 7") == {_post(MEMBER_ROLE_ID, BASE + "/ward:7")}


def test_a_vice_mayor_naming_no_division_is_a_member_at_large():
    assert _posts("Vice Mayor") == {_post(MEMBER_ROLE_ID)}


def test_every_local_name_for_a_member_is_the_one_member_post():
    assert _posts("Council Member", "Select Board Member", "Trustee") == {_post(MEMBER_ROLE_ID)}


def test_an_appointed_role_keeps_its_own_post():
    assert _posts("City Manager") == {_post("city-manager")}


def test_a_role_elected_by_members_wins_over_an_appointed_one_whatever_the_config_order():
    taxonomy = build_taxonomy(
        RoleConfig(
            roles=[
                _role("city-manager", "City Manager", 0, SelectionMethod.APPOINTED),
                _role("vice-mayor", "Vice Mayor", 1, SelectionMethod.ELECTED_BY_MEMBERS),
            ]
        )
    )

    post, _ = parse_labels([_record("p0", "Vice Mayor and City Manager")], JurisdictionContext(jurisdiction_ocdid=JURISDICTION, taxonomy=taxonomy, organization_role_labels={}, organization_names={}))

    assert post == _post(MEMBER_ROLE_ID)


def test_a_mayor_is_still_a_mayor():
    assert _posts("Mayor") == {_post("mayor")}


def test_a_mayor_naming_a_district_is_that_districts_member():
    assert _posts("Mayor District 5") == {_post(MEMBER_ROLE_ID, BASE + "/council_district:5")}


def test_a_mayor_named_on_one_page_and_by_district_on_another_is_that_districts_member():
    post, details = parse_labels(
        [_record("p0", "Mayor"), _record("p0", "Council Member District 5")], JurisdictionContext(jurisdiction_ocdid=JURISDICTION, taxonomy=TAXONOMY, organization_role_labels={}, organization_names={})
    )

    assert post == _post(MEMBER_ROLE_ID, BASE + "/council_district:5")
    assert details.extra_roles == ("mayor",)


def test_an_appointed_deputy_mayor_naming_a_district_is_that_districts_member():
    assert _posts("Deputy Mayor District 4") == {_post(MEMBER_ROLE_ID, BASE + "/council_district:4")}


def test_a_bare_deputy_mayor_keeps_its_own_post():
    assert _posts("Deputy Mayor") == {_post("deputy-mayor")}


_COUNTY_TAXONOMY = build_taxonomy(
    RoleConfig(
        roles=[
            _role("supervisor", "Supervisor", 0, SelectionMethod.ELECTED_BY_VOTERS),
            _role(MEMBER_ROLE_ID, "Member", 1, SelectionMethod.ELECTED_BY_VOTERS),
            _role("chair", "Chair", 2, SelectionMethod.ELECTED_BY_MEMBERS),
            _role("vice-chair", "Vice Chair", 3, SelectionMethod.ELECTED_BY_MEMBERS),
        ]
    )
)


def _board_posts(role_ids: list[str], taxonomy=_COUNTY_TAXONOMY) -> set[PostKey]:
    labels = ["Supervisor, District 1", "Chair, District 3", "Vice Chair, District 5"]
    context = JurisdictionContext(jurisdiction_ocdid=JURISDICTION, taxonomy=taxonomy, organization_role_labels={COUNCIL: {role_id: role_id for role_id in role_ids}}, organization_names={})
    return set(post_keys([_record(f"p{i}", label) for i, label in enumerate(labels)], context))


def test_a_board_of_supervisors_chair_holds_a_supervisor_post_not_a_member_one():
    """Sierra County CA: one board's chairs went to new member posts beside the law's supervisor posts."""
    posts = _board_posts(["supervisor", "chair"])

    assert {post.role_id for post in posts} == {"supervisor"}
    assert len(posts) == 3


def test_a_council_chair_still_holds_a_member_post():
    assert {post.role_id for post in _board_posts([MEMBER_ROLE_ID, "chair"])} == {"supervisor", MEMBER_ROLE_ID}


def test_a_chair_the_law_has_voters_elect_holds_a_chair_post_of_its_own():
    voters_elect_the_chair = build_taxonomy(
        RoleConfig(
            roles=[
                _role("supervisor", "Supervisor", 0, SelectionMethod.ELECTED_BY_VOTERS),
                _role("chair", "Chair", 2, SelectionMethod.ELECTED_BY_VOTERS),
                _role("vice-chair", "Vice Chair", 3, SelectionMethod.ELECTED_BY_MEMBERS),
            ]
        )
    )

    posts = _board_posts(["supervisor", "chair"], voters_elect_the_chair)

    assert _post("chair", BASE + "/council_district:3") in posts


def test_a_supervisor_post_is_named_by_its_holders_page_not_the_law():
    """Colusa CA: the law's "member of the board of supervisors" named every post. A chair whose
    page says only "Chair" has no words for the post's role, so that post keeps the law's."""
    context = JurisdictionContext(
        jurisdiction_ocdid=JURISDICTION,
        taxonomy=_COUNTY_TAXONOMY,
        organization_role_labels={COUNCIL: {"supervisor": "member of the board of supervisors", "chair": "Chair"}},
        organization_names={},
    )
    records = (_record("p0", "Chair and Supervisor, District 1"), _record("p1", "Chair, District 3"))

    roster = derive_roster(Facts(records=records), context)

    assert sorted(roster.post_labels().values()) == [
        "Supervisor, District 1",
        "member of the board of supervisors, District 3",
    ]
