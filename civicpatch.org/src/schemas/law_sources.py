from pydantic import BaseModel, Field
from shared.schemas import LawSource, LawSourceKind


class LawSourceChange(BaseModel):
    """What a person sets on a law source; its source is the route's to stamp, and an edit keeps it."""

    kind: LawSourceKind
    url: str | None = Field(default=None, min_length=1)


class SavedLawSource(LawSource):
    """A law source as stored: its id names it to update or remove."""

    id: str
    jurisdiction_ocdid: str
    added_by_user_id: str | None = None

    def law_source(self) -> LawSource:
        return LawSource.model_validate(self.model_dump(include=set(LawSource.model_fields)))
