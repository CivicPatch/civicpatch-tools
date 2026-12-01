"""The time range a calendar month or day covers, half-open, in UTC: the calendar buckets
`created_at` by UTC day, so its ranges have to start and end on UTC midnights too."""

from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel

MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"
DECEMBER = 12


class TimeRange(BaseModel):
    start: datetime
    end: datetime


def _midnight(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=UTC)


def month_range(month: str) -> TimeRange:
    """`month` is `YYYY-MM`, as MONTH_PATTERN checks."""
    year, number = (int(part) for part in month.split("-"))
    first = date(year, number, 1)
    following = date(year + 1, 1, 1) if number == DECEMBER else date(year, number + 1, 1)
    return TimeRange(start=_midnight(first), end=_midnight(following))


def day_range(day: date) -> TimeRange:
    return TimeRange(start=_midnight(day), end=_midnight(day + timedelta(days=1)))
