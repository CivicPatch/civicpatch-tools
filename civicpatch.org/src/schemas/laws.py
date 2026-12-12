from pydantic import BaseModel, Field
from shared.schemas import Law, SavedLaw

MAX_SAVES = 5000


class LawSave(Law):
    """One law to set as its place's law of that kind, replacing the one there."""

    jurisdiction_ocdid: str = Field(min_length=1)


class LawToUpload(BaseModel):
    """A whole law a person is about to send the file of."""

    jurisdiction_ocdid: str = Field(min_length=1)
    law_id: str = Field(min_length=1)


class ChangedLaw(BaseModel):
    before: SavedLaw
    after: SavedLaw


class SavedLaws(BaseModel):
    added: list[SavedLaw]
    changed: list[ChangedLaw]
    unchanged: list[SavedLaw]

    def rows(self) -> list[SavedLaw]:
        """Every law the call saved, as it now stands."""
        return [*self.added, *[change.after for change in self.changed], *self.unchanged]
