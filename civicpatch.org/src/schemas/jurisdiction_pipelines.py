"""`GET /api/v1/pipeline_runs/by_jurisdiction` and `/flow`: each jurisdiction with a run in flight, its
three pipelines side by side; and per pipeline, how many run, are due, and have open issues."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel

from shared.utils.statuses import PipelineRunKind


class PipelineStage(StrEnum):
    RUNNING = "running"
    DONE = "done"
    # Not running, but an earlier pipeline is, so what this one holds may change when that one ends.
    WAITING = "waiting"
    NOT_RUN = "not_run"


class JurisdictionRef(BaseModel):
    jurisdiction_ocdid: str
    jurisdiction_name: str
    state: str


class RunFact(BaseModel):
    """A run in flight, or a pipeline's last successful run, for one jurisdiction."""

    pipeline_run_id: str
    jurisdiction_ocdid: str
    kind: PipelineRunKind
    status: str
    progress: int | None
    created_at: datetime
    finished_at: datetime | None


class PipelineCell(BaseModel):
    kind: PipelineRunKind
    stage: PipelineStage
    # The run in flight, for its progress and its cancel; None unless running.
    pipeline_run_id: str | None
    status: str | None
    progress: int | None
    started_at: datetime | None
    # The last successful run's end, kept while running or waiting so the reader sees what stands.
    last_done_at: datetime | None


class JurisdictionPipelines(BaseModel):
    jurisdiction_ocdid: str
    jurisdiction_name: str
    state: str
    cells: list[PipelineCell]


class PipelineFlowStep(BaseModel):
    kind: PipelineRunKind
    running: int
    due: int
    open_issues: int
