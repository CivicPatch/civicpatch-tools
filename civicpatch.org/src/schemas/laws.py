from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field
from shared.schemas import Law, SavedLaw
from shared.utils.run_reports import TriedReason

MAX_SAVES = 5000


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


class LawRead(BaseModel):
    """What the place's pipeline 1 runs made of one law: its last read, and why its link failed if it did."""

    model_config = ConfigDict(frozen=True)

    law_id: str
    last_read_at: datetime | None
    parts: int
    failure: TriedReason | None
    # The place's pipeline 1 runs in a row that filed a miss, this law's link among the misses; 0 when it has none.
    failing_runs: int


class LawsPane(BaseModel):
    """What the jurisdiction page's laws pane shows beside the place's own laws, to a signed-in user: pipeline 1's
    failures are issue data, so the public jurisdiction GET never carries it."""

    # Contract: its state's laws, read by the state's runs, so their reads are the state's; none for a state.
    state_laws: list[SavedLaw]
    law_reads: list[LawRead]
