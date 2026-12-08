from datetime import date

from pydantic import BaseModel


class MembershipPeriod(BaseModel, frozen=True):
    """`opened_on`/`closed_on`: UTC days our checks first found them and first found them gone.
    `start_date`/`end_date`: the term as the source wrote it."""

    id: str
    person_id: str
    person_name: str
    post_id: str
    post_label: str
    organization_id: str
    organization_name: str
    jurisdiction_ocdid: str
    role_label: str | None
    label: str | None
    start_date: str | None
    end_date: str | None
    opened_on: date
    closed_on: date | None
    source_labels: list[str]
    source_urls: list[str]
