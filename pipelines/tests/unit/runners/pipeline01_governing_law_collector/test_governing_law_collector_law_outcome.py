"""Which laws a run tried need a reviewer: one with nothing stored, or one a host kept the run out of."""

import pytest
from runners.pipeline01_governing_law_collector.law_outcome import uncollected
from shared.utils.run_reports import TriedReason, TriedUrl

pytestmark = pytest.mark.unit

LAW = "https://ecode360.com/MA2843"


def _part(n: int, reason: TriedReason) -> TriedUrl:
    return TriedUrl(url=f"https://ecode360.com/print/MA2843?guid={n}", reason=reason)


def test_a_law_stored_whole_needs_no_one():
    assert uncollected(LAW, ["version-1"], []) is None


@pytest.mark.parametrize("reason", [TriedReason.FAILED, TriedReason.NOT_THE_TARGET])
def test_a_dead_or_wrong_part_beside_stored_ones_needs_no_one(reason):
    assert uncollected(LAW, ["version-1", "version-2"], [_part(3, reason)]) is None


@pytest.mark.parametrize("reason", [TriedReason.REFUSED, TriedReason.CHALLENGED, TriedReason.DISALLOWED_BY_ROBOTS])
def test_a_law_a_host_kept_the_run_out_of_a_part_of_names_the_law_and_why(reason):
    unread = [_part(2, TriedReason.FAILED), _part(3, reason)]

    assert uncollected(LAW, ["version-1"], unread) == TriedUrl(url=LAW, reason=reason)


def test_a_law_with_nothing_stored_names_the_law_and_its_first_parts_reason():
    unread = [_part(1, TriedReason.FAILED), _part(2, TriedReason.NOT_THE_TARGET)]

    assert uncollected(LAW, [], unread) == TriedUrl(url=LAW, reason=TriedReason.FAILED)
