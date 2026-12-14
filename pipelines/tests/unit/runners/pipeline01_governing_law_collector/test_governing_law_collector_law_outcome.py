import pytest
from runners.pipeline01_governing_law_collector.law_outcome import uncollected
from shared.utils.run_reports import TriedReason, TriedUrl

pytestmark = pytest.mark.unit

LAW = "https://ecode360.com/MA2843"


def _part(n: int, reason: TriedReason) -> TriedUrl:
    return TriedUrl(url=f"https://ecode360.com/print/MA2843?guid={n}", reason=reason)


def test_a_law_with_every_part_read_needs_no_one():
    assert uncollected(LAW, []) is None


@pytest.mark.parametrize(
    "reason", [TriedReason.FAILED, TriedReason.NOT_THE_TARGET, TriedReason.REFUSED, TriedReason.CHALLENGED, TriedReason.DISALLOWED_BY_ROBOTS]
)
def test_any_unread_part_names_the_law_and_why(reason):
    assert uncollected(LAW, [_part(3, reason)]) == TriedUrl(url=LAW, reason=reason)
