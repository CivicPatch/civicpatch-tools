from pydantic import BaseModel, Field
from shared.schemas import Law

MAX_SAVES = 5000


class SavedLaw(Law):
    """A law as stored: its id names it to remove; exactly one of the person and the run is its source."""

    id: str
    jurisdiction_ocdid: str
    added_by_user_id: str | None = None
    pipeline_run_id: str | None = None
    part_of_law_id: str | None = None

    def law(self) -> Law:
        return Law.model_validate(self.model_dump(include=set(Law.model_fields)))


class LawSave(Law):
    """One law to set as its place's law of that kind, replacing the one there."""

    jurisdiction_ocdid: str = Field(min_length=1)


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
