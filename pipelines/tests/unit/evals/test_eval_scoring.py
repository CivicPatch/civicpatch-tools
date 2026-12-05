"""`failing_people` — the per-person diagnostic built from already-computed scores.

It replaced a ~300-line loop that reloaded saved output and re-scored it, i.e. a second
implementation of score_case. That copy had drifted: it carried a designation exemption
written as `d in ["district", "ward"]`, comparing a whole designation to a bare word, so it
never matched and those fields scored a permanent 1.0. Tests here so the replacement cannot
drift the same way.
"""


from types import SimpleNamespace

import pytest
from accuracy import case_dispositions, normalize_field
from scoring import (
    EVAL_TAXONOMY,
    aggregate_case,
    case_score,
    counted_actual,
    counted_gold,
    extra_placements,
    failing_people,
    organization_counts,
    person_precision,
    score_cases,
    with_placements,
)

from shared.utils import name_utils
from tests.factories.extracted_person import extracted_person_factory


def _placed(people: list[tuple[str, str | None]]) -> dict[str, str | None]:
    return {name_utils.name_grouping_key(name): organization for name, organization in people}

pytestmark = pytest.mark.unit


def _person(name, scores, actual=None, expected=None):
    return {
        "person_name": name,
        "scores": scores,
        "actual": actual or {},
        "expected": expected or {},
    }


def test_reports_only_fields_below_their_floor():
    rows = failing_people(
        {"case_a": [_person("Ann", {"name": 1.0, "phone": 0.0})]},
        {"name": 1.0, "phone": 1.0},
    )
    assert [r["field"] for r in rows] == ["phone"]
    assert rows[0]["case_id"] == "case_a" and rows[0]["person"] == "Ann"


def test_carries_the_values_needed_to_diagnose():
    rows = failing_people(
        {"c": [_person("Ann", {"email": 0.0}, {"email": "a@x.com"}, {"email": "b@x.com"})]},
        {"email": 1.0},
    )
    assert rows[0]["expected"] == "b@x.com" and rows[0]["actual"] == "a@x.com"
    assert rows[0]["score"] == 0.0 and rows[0]["threshold"] == 1.0


def test_a_field_the_person_does_not_carry_is_not_a_failure():
    """Recall-only fields are omitted when nothing was expected. Treating an absent key as
    zero is what inflated those dimensions before."""

    assert failing_people({"c": [_person("Ann", {"name": 1.0})]}, {"start_date": 1.0}) == []


def test_untracked_thresholds_are_ignored():
    rows = failing_people({"c": [_person("Ann", {"name": 0.0, "phone": 0.0})]}, {"name": 1.0})
    assert [r["field"] for r in rows] == ["name"]


def test_orders_by_case_so_output_is_stable():
    rows = failing_people(
        {"z": [_person("Z", {"name": 0.0})], "a": [_person("A", {"name": 0.0})]},
        {"name": 1.0},
    )
    assert [r["case_id"] for r in rows] == ["a", "z"]


def test_no_cases_yields_nothing():
    assert failing_people({}, {"name": 1.0}) == []


# --- label decomposition ---
#
# The model returns one record per label now, so a person holding two offices arrives as two
# records sharing a name, and the three set dimensions are derived from the label rather
# than read off the record.


def _dispositions(actual, expected):
    return case_dispositions(actual, expected, EVAL_TAXONOMY)


def test_both_labels_of_a_two_office_person_are_scored():
    """A `{name: person}` lookup keeps only the last record, silently dropping a label."""
    records = [
        extracted_person_factory("Sharlene T. Hetzel", "Council Member Place 2 (West Ward)"),
        extracted_person_factory("Sharlene T. Hetzel", "Mayor Pro-Tem"),
    ]
    found = _dispositions(records, records)
    assert len(found["person"]) == 1
    assert [d.value for d in found["roles"]] == ["correct", "correct"]


def test_a_dropped_second_label_is_a_missing_role():
    expected = [
        extracted_person_factory("Sharlene T. Hetzel", "Council Member Place 2 (West Ward)"),
        extracted_person_factory("Sharlene T. Hetzel", "Mayor Pro-Tem"),
    ]
    found = _dispositions(expected[:1], expected)
    assert sorted(d.value for d in found["roles"]) == ["correct", "false_negative"]


def test_a_label_naming_two_offices_yields_both_roles():
    """Was: a merged label cost a `roles` miss. Now one label per person is the contract, so
    a second office lives inside the same string and both roles must come out of it — the
    published one being the highest-priority."""
    merged = [
        extracted_person_factory("Sharlene T. Hetzel", "Council Member Place 2 (West Ward) and Mayor Pro-Tem")
    ]
    found = _dispositions(merged, merged)
    assert [d.value for d in found["primary_role"]] == ["correct"]
    assert sorted(d.value for d in found["roles"]) == ["correct", "correct"]
    assert [d.value for d in found["district"]] == ["correct"]
    assert [d.value for d in found["designations_other"]] == ["correct"]


def test_primary_role_is_the_highest_priority_one_not_the_first():
    found = _dispositions(
        [extracted_person_factory("A", "Mayor Pro-Tem"), extracted_person_factory("A", "Council Member - Place 2")],
        [extracted_person_factory("A", "Council Member - Place 2"), extracted_person_factory("A", "Mayor Pro-Tem")],
    )
    assert [d.value for d in found["primary_role"]] == ["correct"]


def test_a_wrong_primary_role_is_still_caught():
    """The lenience is only about secondary roles — getting the published one wrong fails."""
    found = _dispositions(
        [extracted_person_factory("A", "Council Member - Place 2")],
        [extracted_person_factory("A", "Mayor")],
    )
    assert sorted(d.value for d in found["primary_role"]) == [
        "false_negative",
        "false_positive",
    ]


def test_division_and_seat_are_counted_apart():
    """Both come out of one label, and only the division half becomes a division_ocdid."""
    records = [extracted_person_factory("Beau Brudney", "Council Member Place 3 (East Ward)")]
    found = _dispositions(records, records)
    assert [d.value for d in found["district"]] == ["correct"]
    assert [d.value for d in found["designations_other"]] == ["correct"]


def test_different_wording_that_decomposes_the_same_is_correct():
    """What the old two-bag scorer punished: the model's phrasing, not its answer."""
    found = _dispositions(
        [extracted_person_factory("Rory Burke", "Council Member Position 4")],
        [extracted_person_factory("Rory Burke", "Councilman Pos. 4")],
    )
    assert [d.value for d in found["roles"]] == ["correct"]
    assert [d.value for d in found["designations_other"]] == ["correct"]


def test_a_body_s_name_for_the_title_passes_roles_and_fails_role_words():
    found = _dispositions(
        [extracted_person_factory("A", "Board of Supervisors, 1st District")],
        [extracted_person_factory("A", "Supervisor, District 1")],
    )
    assert [d.value for d in found["roles"]] == ["correct"]
    assert sorted(d.value for d in found["role_words"]) == ["false_negative", "false_positive"]


@pytest.mark.parametrize(
    "field, produced, fixture",
    [
        # Formats the pipeline collapses before storing, so the eval must too.
        ("phone", "(512) 978-2100", "512-978-2100"),
        ("phone", "512.978.2100", "(512) 978-2100"),
        ("email", "  Todd.Day@RanchoViejoTx.gov ", "todd.day@ranchoviejotx.gov"),
        ("url", "https://www.laportetx.gov/691/Mayor", "http://laportetx.gov/691/Mayor"),
        ("url", "https://laportetx.gov/691/Mayor/", "https://laportetx.gov/691/Mayor"),
    ],
)
def test_normalize_field_matches_what_the_app_stores(field, produced, fixture):
    assert normalize_field(field, produced) == normalize_field(field, fixture)


def test_normalize_field_leaves_fields_the_app_does_not_normalize_alone():
    assert normalize_field("start_date", "2025-05") == "2025-05"
    assert normalize_field("image", " local://a.png ") == "local://a.png"


def test_normalize_field_is_empty_for_absent_values():
    assert normalize_field("phone", None) == ""
    assert normalize_field("url", "") == ""


def test_normalize_field_keeps_an_unparseable_phone_from_matching_a_real_one():
    assert normalize_field("phone", "call city hall") != normalize_field(
        "phone", "(512) 978-2100"
    )


def test_a_contact_detail_on_one_record_answers_for_the_person():
    """Contact details belong to the person, so a second record's null must not erase it."""
    found = _dispositions(
        [
            extracted_person_factory("Sharlene T. Hetzel", "Mayor Pro-Tem"),
            extracted_person_factory("Sharlene T. Hetzel", "Council Member Place 2", phone="(325) 625-5114"),
        ],
        [extracted_person_factory("Sharlene T. Hetzel", "Mayor Pro-Tem", phone="325-625-5114")],
    )
    assert [d.value for d in found["phone"]] == ["correct"]


# --- case score ---


def _case_score(actual, expected):
    return case_score(aggregate_case(score_cases(actual, expected)), person_precision(actual, expected))


def test_a_perfect_roster_scores_one():
    records = [extracted_person_factory("Kirk Watson", "Mayor"), extracted_person_factory("Natasha Harper-Madison", "District 1 Council Member")]
    assert _case_score(records, records) == 1.0


def test_expecting_nobody_and_returning_nobody_scores_one():
    assert _case_score([], []) == 1.0


def test_returning_people_when_nobody_was_expected_scores_zero():
    assert _case_score([extracted_person_factory("Invented Person", "Mayor")], []) == 0.0


def test_returning_nobody_when_people_were_expected_scores_zero():
    assert _case_score([], [extracted_person_factory("Kirk Watson", "Mayor")]) == 0.0


def test_invented_people_scale_the_case_score_down():
    real = [extracted_person_factory("Kirk Watson", "Mayor")]
    padded = real + [extracted_person_factory("Invented Person", "Council Member")]
    assert _case_score(padded, real) == 0.5


def test_person_precision_counts_a_two_office_person_once():
    records = [extracted_person_factory("Sharlene T. Hetzel", "Mayor Pro-Tem"), extracted_person_factory("Sharlene T. Hetzel", "Council Member Place 2")]
    assert person_precision(records, records[:1]) == 1.0


def test_a_pick_is_right_wrong_none_or_missing_against_the_gold():

    actual = [
        ("Ann Lee", "Council"),
        ("Bo Ray", "Office of the Mayor"),
        ("Cy Fox", None),
    ]
    expected = [
        {"name": "Ann Lee", "organization": "Council"},
        {"name": "Bo Ray", "organization": "Council"},
        {"name": "Cy Fox", "organization": "Council"},
        {"name": "Di Moss", "organization": "Council"},
        {"name": "Ed Park"},
    ]

    assert organization_counts(_placed(actual), expected) == {"right": 1, "wrong": 1, "none": 1, "missing": 1}


def test_a_gold_listing_two_organizations_accepts_either():

    actual = [("Sandra Staples", "Office of the Mayor")]
    expected = [{"name": "Sandra Staples", "organization": ["Council", "Office of the Mayor"]}]

    assert organization_counts(_placed(actual), expected)["right"] == 1


def test_an_officer_the_gold_files_outside_every_body_is_never_counted():
    """Only tier 1 is counted: a sheriff the gold lists with organization none is neither missed nor an extra."""
    gold = [
        {"name": "Ann Lee", "label": "Supervisor", "organization": "Board of Supervisors"},
        {"name": "Bo Ray", "label": "Sheriff", "organization": "none"},
        {"name": "Cy Fox", "label": "Assessor", "organization": "none"},
    ]
    actual = [extracted_person_factory("Ann Lee", "Supervisor"), extracted_person_factory("Bo Ray", "Sheriff")]

    assert [person["name"] for person in counted_gold(gold)] == ["Ann Lee"]
    assert [person.name for person in counted_actual(actual, gold)] == ["Ann Lee"]


def test_an_extra_is_in_a_body_or_the_bucket_and_unplaced_is_the_bucket():
    actual = [
        ("Ann Lee", "Council"),
        ("Bo Ray", "Council"),
        ("Cy Fox", "City Officers"),
        ("Di Moss", None),
    ]
    expected = [{"name": "Ann Lee", "organization": "Council"}]

    counts = extra_placements(_placed(actual), expected, {"City Officers"})

    assert counts == {"extra_in_a_body": 1, "extra_in_the_bucket": 2}


def test_an_extras_row_names_where_it_was_placed_and_a_missed_persons_row_is_unchanged():
    rows = [
        {"subject": "Bo Ray", "field": "person", "expected": "—", "actual": "present"},
        {"subject": "Di Moss", "field": "person", "expected": "present", "actual": "—"},
        {"subject": "Ann Lee", "field": "phone", "expected": "1", "actual": "2"},
    ]

    annotated = with_placements(rows, _placed([("Bo Ray", "Council"), ("Ann Lee", "Council")]))

    assert annotated[0]["placed_in"] == "Council"
    assert annotated[1:] == rows[1:]
