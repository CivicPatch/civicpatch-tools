from datetime import datetime, timezone

import pytest

from core.projection.source_urls import filter_source_records
from core.projection.facts import SourceRecord

_T = datetime(2026, 1, 1, tzinfo=timezone.utc)
ROSTER = "https://example.gov/council"
ALICE_BIO = "https://example.gov/council/alice-ng"
BOB_BIO = "https://example.gov/council/bob-li"


def record(
    page: str,
    url: str | None = None,
    phone: str | None = None,
    email: str | None = None,
) -> SourceRecord:
    return SourceRecord(
        id=page,
        changeset_id="c1",
        created_at=_T,
        person_id="alice",
        organization_id="council",
        name="Alice Ng",
        label="member",
        source_url=page,
        url=url,
        phone=phone,
        email=email,
    )


def pages(records: list[SourceRecord]) -> set[str]:
    return {record.source_url for record in filter_source_records(records)}


@pytest.mark.unit
def test_pages_stating_part_of_what_another_states_are_dropped():
    records = [
        record(ALICE_BIO, phone="555-0100", email="alice@example.gov"),
        record(ROSTER, phone="555-0100"),
        record(BOB_BIO, phone="555-0100"),
    ]

    assert pages(records) == {ALICE_BIO}


@pytest.mark.unit
def test_among_equal_pages_their_own_page_wins():
    """Every bio page's sidebar lists the whole board with the same details."""
    records = [
        record(ALICE_BIO, url=ALICE_BIO, phone="555-0100"),
        record(ROSTER, url=ALICE_BIO, phone="555-0100"),
        record(BOB_BIO, url=ALICE_BIO, phone="555-0100"),
    ]

    assert pages(records) == {ALICE_BIO}


@pytest.mark.unit
def test_equal_pages_without_an_own_page_all_stay():
    records = [record(ROSTER, phone="555-0100"), record(BOB_BIO, phone="555-0100")]

    assert pages(records) == {ROSTER, BOB_BIO}


@pytest.mark.unit
def test_pages_that_disagree_both_stay():
    records = [record(ROSTER, phone="555-0100"), record(BOB_BIO, phone="555-0199")]

    assert pages(records) == {ROSTER, BOB_BIO}


@pytest.mark.unit
def test_their_own_page_loses_to_a_page_that_says_more():
    records = [
        record(ALICE_BIO, url=ALICE_BIO),
        record(ROSTER, url=ALICE_BIO, phone="555-0100"),
    ]

    assert pages(records) == {ROSTER}


@pytest.mark.unit
def test_the_same_page_spelled_differently_is_one_page():
    records = [
        record("http://www.example.gov/council/alice-ng/", url=ALICE_BIO),
        record(ROSTER, url=ALICE_BIO),
    ]

    assert pages(records) == {"http://www.example.gov/council/alice-ng/"}
