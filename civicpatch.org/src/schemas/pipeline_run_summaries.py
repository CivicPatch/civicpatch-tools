from datetime import date, datetime

from pydantic import BaseModel

from shared.utils.statuses import PipelineRunKind


class RunCalendarDay(BaseModel):
    """How many runs of one pipeline started on one UTC day, every state together."""

    day: date
    kind: PipelineRunKind
    runs: int


class DayRun(BaseModel):
    pipeline_run_id: str
    created_at: datetime
    finished_at: datetime | None
    jurisdiction_ocdid: str
    name: str | None
    kind: PipelineRunKind
    # The lifecycle status, or a pipeline's own step name while it runs.
    status: str | None


class RunDayPage(BaseModel):
    total: int
    rows: list[DayRun]
