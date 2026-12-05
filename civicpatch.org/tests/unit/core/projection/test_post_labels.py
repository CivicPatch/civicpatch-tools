from datetime import datetime, timedelta, timezone

import pytest

from core.projection.facts import Claim, ClaimKind, EntityType, Facts, PostKey
from core.projection.jurisdiction_context import JurisdictionContext
from core.projection.membership_details import RoleWords
from core.projection.people import Membership, Person
from core.projection.post_labels import POST_LABEL_FIELD, derive_posts, post_role_label
from core.projection.roster import roster_of
from shared.schemas import Role, RoleConfig
from shared.utils.taxonomy import build_taxonomy

_TAXONOMY = build_taxonomy(RoleConfig(roles=[Role(id="member", label="Member")]))
_COUNCIL = "org-council"
_POST = PostKey(organization_id=_COUNCIL, role_id="member", division_ocdid="ocd-division/country:us/state:zz")
_WARD_1 = PostKey(organization_id=_COUNCIL, role_id="member", division_ocdid="ocd-division/country:us/state:zz/ward:1")
_T = datetime(2026, 1, 1, tzinfo=timezone.utc)
_CONTEXT = JurisdictionContext(
    jurisdiction_ocdid="ocd-jurisdiction/country:us/state:zz/government",
    taxonomy=_TAXONOMY,
    organization_role_labels={_COUNCIL: {"member": "Councilor"}},
    organization_names={},
)


@pytest.mark.unit
def test_a_post_is_named_by_what_its_organization_calls_the_role():
    labels = {_COUNCIL: {"member": "Select Board Member"}}

    assert post_role_label(_POST, labels, {}, _TAXONOMY) == "Select Board Member"


@pytest.mark.unit
def test_else_the_roles_own_label_names_it():
    assert post_role_label(_POST, {}, {}, _TAXONOMY) == "Member"


@pytest.mark.unit
def test_a_post_on_the_unmatched_placeholder_is_called_unmatched():
    post = _POST.model_copy(update={"role_id": "unmatched"})

    assert post_role_label(post, {}, {}, _TAXONOMY) == "Unmatched"


def _named(post: PostKey, label: str, minutes: int = 0) -> Claim:
    return Claim(
        id=f"c{minutes}",
        changeset_id="cs1",
        created_at=_T + timedelta(minutes=minutes),
        entity_type=EntityType.POST,
        entity_id=post.post_id,
        field_path=POST_LABEL_FIELD,
        kind=ClaimKind.ACCEPT,
        value=label,
    )


def _held(post: PostKey, words: str | None = None, minutes: int = 0) -> Membership:
    role_words = RoleWords(text=words, read_at=_T + timedelta(minutes=minutes)) if words else None
    return Membership(post=post, opened_at=_T, role_words=role_words)


@pytest.mark.unit
def test_a_post_nobody_named_is_its_organizations_role_and_division():
    [post] = derive_posts([_held(_WARD_1)], Facts(), _CONTEXT)

    assert (post.role_label, post.label) == ("Councilor", "Councilor, Ward 1")


@pytest.mark.unit
def test_a_reviewers_name_is_the_posts_label_and_leaves_its_role_label():
    [post] = derive_posts([_held(_WARD_1)], Facts(claims=(_named(_WARD_1, "Position 8"),)), _CONTEXT)

    assert (post.role_label, post.label) == ("Councilor", "Position 8")


@pytest.mark.unit
def test_the_newest_name_wins_whatever_order_the_claims_come_in():
    facts = Facts(claims=(_named(_WARD_1, "Position 9", minutes=5), _named(_WARD_1, "Position 8")))

    [post] = derive_posts([_held(_WARD_1)], facts, _CONTEXT)

    assert post.label == "Position 9"


@pytest.mark.unit
def test_a_roster_names_each_post_its_people_hold_once():
    people = (
        Person(id="p1", memberships=(Membership(post=_WARD_1, opened_at=_T),)),
        Person(id="p2", memberships=(Membership(post=_WARD_1, opened_at=_T), Membership(post=_POST, opened_at=_T))),
    )

    roster = roster_of(people, Facts(), _CONTEXT)

    assert roster.post_labels() == {_WARD_1.post_id: "Councilor, Ward 1", _POST.post_id: "Councilor"}


@pytest.mark.unit
def test_a_holders_page_words_name_the_post_over_the_organizations():
    [post] = derive_posts([_held(_WARD_1, "Councilmember")], Facts(), _CONTEXT)

    assert (post.role_label, post.label) == ("Councilmember", "Councilmember, Ward 1")


@pytest.mark.unit
def test_the_newest_holders_words_win_whatever_order_the_holders_come_in():
    held = [_held(_WARD_1, "Alderman", minutes=5), _held(_WARD_1, "Councilmember")]

    [post] = derive_posts(held, Facts(), _CONTEXT)

    assert post.role_label == "Alderman"


@pytest.mark.unit
def test_a_holder_with_no_words_for_the_role_leaves_another_holders_words():
    """A "Vice Mayor" on a member post names no member role; the members beside them still do."""
    held = [_held(_WARD_1, "Councilmember"), _held(_WARD_1, minutes=5)]

    [post] = derive_posts(held, Facts(), _CONTEXT)

    assert post.role_label == "Councilmember"


@pytest.mark.unit
def test_a_reviewers_name_wins_over_the_pages_words():
    [post] = derive_posts([_held(_WARD_1, "Councilmember")], Facts(claims=(_named(_WARD_1, "Position 8"),)), _CONTEXT)

    assert (post.role_label, post.label) == ("Councilmember", "Position 8")


_CITY_COUNCIL = _CONTEXT.model_copy(update={"organization_names": {_COUNCIL: "City Council"}})
_SELECT_BOARD = _CONTEXT.model_copy(
    update={"organization_role_labels": {_COUNCIL: {"member": "Select Board Member"}}, "organization_names": {_COUNCIL: "Select Board"}}
)
_NO_ORGANIZATION_LABEL = _CONTEXT.model_copy(update={"organization_role_labels": {}, "organization_names": {_COUNCIL: "City Council"}})


@pytest.mark.unit
def test_page_words_naming_the_organization_leave_the_organizations_label():
    """Westmorland CA lists its members under "Council"."""
    [post] = derive_posts([_held(_POST, "Council")], Facts(), _CITY_COUNCIL)

    assert post.role_label == "Councilor"


@pytest.mark.unit
def test_page_words_naming_the_organization_match_whatever_its_spacing():
    [post] = derive_posts([_held(_POST, "Selectboard")], Facts(), _SELECT_BOARD)

    assert post.role_label == "Select Board Member"


@pytest.mark.unit
def test_a_bare_member_from_the_page_leaves_the_organizations_label():
    [post] = derive_posts([_held(_POST, "Member")], Facts(), _SELECT_BOARD)

    assert post.role_label == "Select Board Member"


@pytest.mark.unit
def test_a_bare_member_post_reads_as_its_organizations():
    [post] = derive_posts([_held(_POST, "Council")], Facts(), _NO_ORGANIZATION_LABEL)

    assert post.role_label == "City Council Member"


@pytest.mark.unit
def test_page_words_for_the_role_still_name_the_post():
    [post] = derive_posts([_held(_POST, "Councilor")], Facts(), _NO_ORGANIZATION_LABEL)

    assert post.role_label == "Councilor"


@pytest.mark.unit
def test_a_role_word_inside_a_longer_word_of_the_name_still_names_the_post():
    commissioners = _CONTEXT.model_copy(update={"organization_role_labels": {}, "organization_names": {_COUNCIL: "Board of County Commissioners"}})

    [post] = derive_posts([_held(_POST, "Commissioner")], Facts(), commissioners)

    assert post.role_label == "Commissioner"
