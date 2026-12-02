"""Which pages to cite for a person: a page that states only part of what another page states
about them is dropped, and among the rest, the page at the person's own url wins.

A roster in a bio page's sidebar names everyone, so without this every bio page cites every
member.
"""

from collections.abc import Iterable, Sequence

from shared.utils.url_utils import canonical_url

from core.projection.facts import Facts, SourceRecord
from core.projection.field_value import current_records

STATED_FIELDS = ("label", "url", "phone", "email", "image", "start_date", "end_date")


def _stated(record: SourceRecord) -> set[tuple[str, str]]:
    pairs = set()
    for field in STATED_FIELDS:
        value = getattr(record, field)
        if value:
            pairs.add((field, value))
    return pairs


def _stated_by_page(records: Sequence[SourceRecord]) -> dict[str, frozenset[tuple[str, str]]]:
    by_page: dict[str, set[tuple[str, str]]] = {}
    for record in records:
        page = canonical_url(record.source_url)
        by_page.setdefault(page, set()).update(_stated(record))
    return {page: frozenset(pairs) for page, pairs in by_page.items()}


def _says_less(pairs: frozenset[tuple[str, str]], other: frozenset[tuple[str, str]]) -> bool:
    return pairs != other and pairs.issubset(other)


def filter_source_records(records: Sequence[SourceRecord]) -> list[SourceRecord]:
    stated = _stated_by_page(records)
    richest = set()
    for page, pairs in stated.items():
        if not any(_says_less(pairs, other) for other in stated.values()):
            richest.add(page)

    own_pages = set()
    for record in records:
        if record.url and canonical_url(record.url) in richest:
            own_pages.add(canonical_url(record.url))

    kept = own_pages or richest
    return [record for record in records if canonical_url(record.source_url) in kept]


def source_urls(members: Iterable[str], facts: Facts) -> tuple[str, ...]:
    records = filter_source_records(current_records(members, facts))
    return tuple(sorted({record.source_url for record in records}))
