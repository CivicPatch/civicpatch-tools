"""The questions cp.org asks of a governing-law run's report: did it store anything, or meet a block."""

import pytest

from shared.utils.run_reports import GoverningLawReport, MissDetail, TriedReason, TriedUrl

pytestmark = pytest.mark.unit

_SITE = "http://www.malheurco.org"


def _report(uncollected: list[TriedUrl]) -> GoverningLawReport:
    return GoverningLawReport(tried=uncollected, uncollected=uncollected)


def test_a_refusal_challenge_or_robots_rule_is_a_block_and_unpicked_parts_are_not():
    for reason in (TriedReason.REFUSED, TriedReason.CHALLENGED, TriedReason.DISALLOWED_BY_ROBOTS):
        assert _report([TriedUrl(url=_SITE, reason=reason)]).blocked
    assert not _report([TriedUrl(url=_SITE, reason=TriedReason.PARTS_UNPICKED)]).blocked


def test_a_refused_part_beside_stored_ones_is_tried_but_no_block():
    report = GoverningLawReport(law_version_ids=["version-1"], tried=[TriedUrl(url=f"{_SITE}/ch-2", reason=TriedReason.REFUSED)])

    assert not report.blocked


def test_a_run_with_no_answer_met_no_block_and_stored_nothing():
    report = GoverningLawReport()

    assert not report.blocked
    assert not report.stored_anything
