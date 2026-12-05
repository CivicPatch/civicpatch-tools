"""What `parse_labels` must answer.

Today's `derived_posts` rule, kept: one person's labels in one organization parse together,
the highest-priority role wins, an unknown label still lands on the organization's unmatched
post.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from shared.schemas import Role, RoleConfig, RoleStatus
from shared.utils.taxonomy import UNMATCHED_ROLE_ID, build_taxonomy

from core.projection.facts import PostKey, SourceRecord
from core.projection.membership_details import LabelDetails, RoleWords
from core.projection.posts import parse_labels
from core.projection.jurisdiction_context import JurisdictionContext

_T = datetime(2026, 1, 1, tzinfo=timezone.utc)
JURISDICTION = "ocd-jurisdiction/country:us/state:tx/place:alpha/government"
BASE = "ocd-division/country:us/state:tx/place:alpha"
COUNCIL = "council"


def _role(id_, label, aliases, priority):
    return Role(
        id=id_,
        label=label,
        status=RoleStatus.ACTIVE,
        aliases=aliases,
        priority=priority,
        is_unique=False,
    )


ROLES = [
    _role("mayor", "Mayor", [], 10),
    _role("council-member", "Council Member", ["Councilman"], 500),
]
TAXONOMY = build_taxonomy(RoleConfig(roles=ROLES))


def record(id: str, label: str, minutes: int = 0) -> SourceRecord:
    """Alice seen under `label` on the council page. `minutes` orders the records."""
    return SourceRecord(
        id=id,
        changeset_id="c1",
        created_at=_T + timedelta(minutes=minutes),
        person_id="alice",
        organization_id=COUNCIL,
        name="Alice Ng",
        label=label,
        source_url="https://example.gov/council",
    )


def key(role_id: str, division: str = BASE) -> PostKey:
    return PostKey(organization_id=COUNCIL, role_id=role_id, division_ocdid=division)


def post_for(records) -> PostKey:
    return parse_labels(records, JurisdictionContext(jurisdiction_ocdid=JURISDICTION, taxonomy=TAXONOMY, organization_role_labels={}, organization_names={}))[0]


def details(*labels: str) -> LabelDetails:
    records = [record(f"r{i}", label, minutes=i) for i, label in enumerate(labels)]
    return parse_labels(records, JurisdictionContext(jurisdiction_ocdid=JURISDICTION, taxonomy=TAXONOMY, organization_role_labels={}, organization_names={}))[1]


@pytest.mark.unit
def test_a_posts_id_is_a_pure_function_of_its_key():
    """The fold must address a post it has just derived, before any row exists. A lookup in
    `posts` cannot serve: R6 truncates that table and rebuilds it from facts."""
    assert key("mayor").post_id == key("mayor").post_id
    assert uuid.UUID(key("mayor").post_id)
    assert key("mayor").post_id != key("council-member").post_id
    assert key("mayor").post_id != key("mayor", division=BASE + "/council_district:3").post_id


@pytest.mark.unit
def test_a_posts_id_never_changes():
    """Every membership claim is addressed by `uuid5(person_id, post_id)`, so changing this
    encoding orphans all of them silently."""
    stable = PostKey(
        organization_id="11111111-1111-1111-1111-111111111111",
        role_id="mayor",
        division_ocdid="ocd-division/country:us/state:tx/place:alpha",
    )

    assert stable.post_id == "6b8b8b58-64cb-5dc2-8418-4354ee907624"


@pytest.mark.unit
def test_a_known_label_maps_to_its_role():
    assert post_for([record("r1", "Mayor")]) == key("mayor")


@pytest.mark.unit
def test_an_alias_maps_to_its_role():
    assert post_for([record("r1", "Councilman")]) == key(
        "council-member"
    )


@pytest.mark.unit
def test_an_unknown_label_still_lands_on_a_post():
    """The person keeps a membership, under the unmatched role, with the label right there for
    a human to map later. Today's behaviour, kept on purpose."""
    assert post_for([record("r1", "Grand Vizier")]) == key(
        UNMATCHED_ROLE_ID
    )


@pytest.mark.unit
def test_several_labels_pick_the_highest_priority_role():
    """One post per organization from evidence: two pages calling Alice two things is one
    membership, under the role that outranks."""
    records = [
        record("r1", "Council Member", minutes=1),
        record("r2", "Mayor", minutes=2),
    ]

    assert post_for(records) == key("mayor")


@pytest.mark.unit
def test_a_district_in_the_label_sets_the_division():
    result = post_for([record("r1", "Council Member District 3")])

    assert result.role_id == "council-member"
    assert result.division_ocdid.endswith("council_district:3")


@pytest.mark.unit
def test_each_changeset_parses_on_its_own():
    """Called once per changeset, never across them. Monday's Mayor and Tuesday's District 5
    are two posts, not a Mayor of District 5; District 2 then District 5 are two posts, not
    the first division forever."""
    monday = post_for([record("r1", "Mayor", minutes=1)])
    tuesday = post_for(
        [record("r2", "Council Member District 5", minutes=2)]
    )
    later = post_for(
        [record("r3", "Council Member District 2", minutes=3)]
    )

    assert monday == key("mayor")
    assert tuesday.role_id == "council-member"
    assert tuesday.division_ocdid.endswith("council_district:5")
    assert later.division_ocdid.endswith("council_district:2")
    assert len({monday, tuesday, later}) == 3


@pytest.mark.unit
def test_the_answer_does_not_depend_on_the_order_the_records_arrive():
    """R6, and the first label naming a division decides it, so the order the labels are
    parsed in has to be the records' own order rather than the loader's."""
    records = [
        record("r1", "Council Member District 3", minutes=1),
        record("r2", "Council Member District 5", minutes=2),
    ]

    forwards = post_for(records)
    backwards = post_for(list(reversed(records)))

    assert forwards == backwards
    assert forwards.division_ocdid.endswith("council_district:3")


@pytest.mark.unit
def test_a_plain_label_carries_nothing_beyond_its_role():
    assert details("Mayor") == LabelDetails(role_words=RoleWords(text="Mayor", read_at=_T))


@pytest.mark.unit
def test_a_designation_that_names_no_division_is_kept():
    assert details("Council Member Place 3").designations == ("Place 3",)


@pytest.mark.unit
def test_a_second_known_role_is_an_extra_role_and_the_winner_is_not():
    assert details("Mayor and Council Member").extra_roles == ("council-member",)


@pytest.mark.unit
def test_residue_beside_a_known_role_is_unmatched_text_too():
    assert details("Council Member, Liaison to Parks").unmatched_text == ("Liaison to Parks",)
    assert details("Council Member East").unmatched_text == ("East",)


@pytest.mark.unit
def test_residue_from_a_label_with_no_role_is_unmatched_text():
    assert details("Harbor Commissioner").unmatched_text == ("Harbor Commissioner",)


@pytest.mark.unit
def test_labels_across_records_are_parsed_together():
    assert details("Council Member", "Council Member Place 3").designations == ("Place 3",)


@pytest.mark.unit
def test_at_large_with_no_value_names_the_whole_jurisdiction_and_leaves_nothing_over():
    assert post_for([record("r1", "Council Member At-Large")]) == key("council-member")
    assert details("Council Member At-Large") == LabelDetails(role_words=RoleWords(text="Council Member", read_at=_T))


@pytest.mark.unit
def test_every_losing_role_is_kept_in_rank_order():
    """The corpus has labels naming five roles; keeping only the first loser dropped the rest."""
    roles = [
        _role("mayor", "Mayor", [], 10),
        _role("chair", "Chair", [], 200),
        _role("vice-chair", "Vice Chair", [], 300),
        _role("council-member", "Council Member", [], 500),
    ]
    records = [
        record("r1", "Chair", minutes=1),
        record("r2", "Vice Chair", minutes=2),
        record("r3", "Council Member", minutes=3),
    ]

    post, found = parse_labels(records, JurisdictionContext(jurisdiction_ocdid=JURISDICTION, taxonomy=build_taxonomy(RoleConfig(roles=roles)), organization_role_labels={}, organization_names={}))

    assert post == key("chair")
    assert found.extra_roles == ("vice-chair", "council-member")


@pytest.mark.unit
def test_a_second_label_naming_no_known_role_is_unmatched_not_an_extra_role():
    found = details("Council Member", "Harbormaster")

    assert found.extra_roles == ()
    assert found.unmatched_text == ("Harbormaster",)


@pytest.mark.unit
def test_an_unknown_label_beside_a_known_one_still_reaches_triage():
    assert details("Mayor", "Dogcatcher").unmatched_text == ("Dogcatcher",)


_LABEL_ROLES = [
    _role("mayor", "Mayor", [], 10),
    _role("chair", "Chair", [], 200),
    _role("vice-chair", "Vice Chair", [], 300),
    _role("mayor-pro-tem", "Mayor Pro Tem", [], 400),
    _role("council-member", "Council Member", [], 500),
]


def _label(*labels: str) -> str | None:
    records = [record(f"r{i}", label, minutes=i) for i, label in enumerate(labels)]
    taxonomy = build_taxonomy(RoleConfig(roles=_LABEL_ROLES))
    return parse_labels(records, JurisdictionContext(jurisdiction_ocdid=JURISDICTION, taxonomy=taxonomy, organization_role_labels={}, organization_names={}))[1].derived_membership_label


@pytest.mark.unit
@pytest.mark.parametrize(
    ("labels", "expected"),
    [
        (("Council Member Place 3",), "Place 3"),
        (("Chair", "Vice Chair", "Council Member"), "Vice Chair, Council Member"),
        (("Council Member Position 2", "Mayor Pro Tem"), "Position 2, Council Member"),
        (("Mayor",), None),
        (("Council Member District 3",), None),
        (("Council Member, District 3, Place 1",), "Place 1"),
    ],
)
def test_the_derived_label_is_designations_then_extra_roles_then_unmatched_text(labels, expected):
    """Only what the post does not already say: its role and its division never appear."""
    assert _label(*labels) == expected


@pytest.mark.unit
def test_unmatched_text_comes_last_in_the_derived_label():
    assert _label("Council Member Place 3", "Harbormaster") == "Place 3, Harbormaster"


@pytest.mark.unit
def test_the_posts_role_keeps_the_pages_own_words():
    assert details("Councilman District 3").role_words == RoleWords(text="Councilman", read_at=_T)


@pytest.mark.unit
def test_the_newest_label_with_words_for_the_role_gives_them():
    words = details("Council Member District 3", "Councilman District 3").role_words

    assert words == RoleWords(text="Councilman", read_at=_T + timedelta(minutes=1))
