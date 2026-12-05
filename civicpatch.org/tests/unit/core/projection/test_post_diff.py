from datetime import datetime, timezone

import pytest

from core.projection.facts import PostKey
from core.projection.people import Membership, Person
from core.projection.post_diff import PostChanges, RoleLabelChange, RoleMove, post_changes
from core.projection.post_labels import Post
from core.projection.roster import Roster

BOARD = "11111111-1111-1111-1111-111111111111"
OFFICERS = "22222222-2222-2222-2222-222222222222"
COUNTY = "ocd-division/country:us/state:ca/county:sierra"
DISTRICT_1 = f"{COUNTY}/council_district:1"
_T = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _key(organization_id: str, role_id: str, division_ocdid: str = COUNTY) -> PostKey:
    return PostKey(organization_id=organization_id, role_id=role_id, division_ocdid=division_ocdid)


def _person(person_id: str, *posts: PostKey) -> Person:
    return Person(id=person_id, name=person_id, memberships=tuple(Membership(post=post, opened_at=_T) for post in posts))


def _roster(*people: Person, posts: tuple[Post, ...] = ()) -> Roster:
    return Roster(people=people, posts=posts)


@pytest.mark.unit
def test_a_chair_moved_onto_the_board_s_own_role_is_a_role_move():
    stored = _roster(_person("ann", _key(BOARD, "member")))
    derived = _roster(_person("ann", _key(BOARD, "supervisor", DISTRICT_1)))

    assert post_changes(stored, derived) == PostChanges(role_moves=(RoleMove(before="member", after="supervisor"),))


@pytest.mark.unit
def test_a_move_between_organizations_or_divisions_alone_is_not_a_role_move():
    stored = _roster(_person("ann", _key(OFFICERS, "member")), _person("bo", _key(BOARD, "supervisor", COUNTY)))
    derived = _roster(_person("ann", _key(BOARD, "supervisor")), _person("bo", _key(BOARD, "supervisor", DISTRICT_1)))

    assert post_changes(stored, derived).role_moves == ()


@pytest.mark.unit
def test_a_post_whose_role_label_changed_is_listed_with_both_labels():
    key = _key(BOARD, "supervisor", DISTRICT_1)
    stored = _roster(posts=(Post(key=key, role_label="Member", label="Member District 1"),))
    derived = _roster(posts=(Post(key=key, role_label="Supervisor", label="Supervisor District 1"),))

    assert post_changes(stored, derived).role_label_changes == (
        RoleLabelChange(role_id="supervisor", before="Member", after="Supervisor"),
    )


@pytest.mark.unit
def test_a_post_only_one_side_holds_has_no_role_label_change():
    stored = _roster(posts=(Post(key=_key(BOARD, "member"), role_label="Member", label="Member"),))
    derived = _roster(posts=(Post(key=_key(BOARD, "supervisor"), role_label="Supervisor", label="Supervisor"),))

    assert post_changes(stored, derived).role_label_changes == ()
