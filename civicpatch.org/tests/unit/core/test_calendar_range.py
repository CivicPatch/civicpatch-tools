from datetime import UTC, date, datetime

import pytest

from core.calendar_range import day_range, month_range

pytestmark = pytest.mark.unit


def test_a_month_runs_from_its_first_midnight_to_the_next_months():
    span = month_range("2026-11")
    assert (span.start, span.end) == (
        datetime(2026, 11, 1, tzinfo=UTC),
        datetime(2026, 12, 1, tzinfo=UTC),
    )


def test_december_ends_at_the_next_year():
    assert month_range("2026-12").end == datetime(2027, 1, 1, tzinfo=UTC)


def test_a_day_runs_to_the_next_midnight_across_a_month_end():
    span = day_range(date(2026, 1, 31))
    assert (span.start, span.end) == (
        datetime(2026, 1, 31, tzinfo=UTC),
        datetime(2026, 2, 1, tzinfo=UTC),
    )
