"""What a membership's own records say about it, beyond which post it is.

`LabelDetails` is filled by `posts.parse_labels`, which reads the labels once for both
answers.
"""

from collections.abc import Sequence
from datetime import datetime

from pydantic import BaseModel

from core.projection.source_urls import filter_source_records
from core.projection.facts import Claim, SourceRecord, latest_first


class MembershipSource(BaseModel, frozen=True):
    note: str | None = None
    url: str | None = None


class RoleWords(BaseModel, frozen=True):
    """The words one read's label used for its post's role ("Supervisor"), and when it was read."""

    text: str
    read_at: datetime


class LabelDetails(BaseModel, frozen=True):
    designations: tuple[str, ...] = ()
    unmatched_text: tuple[str, ...] = ()
    # Role ids beyond the post's own.
    extra_roles: tuple[str, ...] = ()
    # The three above as one string, what a membership is called when nobody has said.
    derived_membership_label: str | None = None
    # None when the newest label has no words for the post's role ("Vice Mayor" on a member post).
    role_words: RoleWords | None = None


class MembershipRecords(BaseModel, frozen=True):
    """One person's records in one post, the evidence for one membership, and what the newest
    read's labels said."""

    records: tuple[SourceRecord, ...] = ()
    details: LabelDetails = LabelDetails()


def first_seen(facts: Sequence[SourceRecord | Claim]) -> datetime:
    return min(fact.created_at for fact in facts)


def membership_sources(records: Sequence[SourceRecord]) -> tuple[MembershipSource, ...]:
    pairs = dict.fromkeys(
        (record.label, record.source_url)
        for record in sorted(filter_source_records(records), key=latest_first)
    )
    return tuple(MembershipSource(note=label, url=url) for label, url in pairs)
