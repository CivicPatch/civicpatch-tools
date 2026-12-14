"""`GET /api/v1/pipeline_runs/by_jurisdiction` and `/flow`: jurisdictions with their three pipelines side
by side, each with its run in flight and how its latest run went; and per pipeline, the counts behind them."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from shared.utils.statuses import PipelineRunKind


class PipelineOutcome(StrEnum):
    """How one pipeline went for one jurisdiction: its run started last of those finished and not cancelled.
    Worst first."""

    FAILED = "failed"
    # Succeeded, and filed issues that are still pending.
    WARNING = "warning"
    NOT_RUN = "not_run"
    OK = "ok"


class OutcomeFilter(BaseModel):
    """Which (jurisdiction, pipeline) cells match. An empty set picks every value; `running` overrides
    the outcome and issue-type picks."""

    model_config = ConfigDict(frozen=True)

    state_code: str | None
    name_query: str | None
    jurisdiction_ocdid: str | None
    outcomes: frozenset[PipelineOutcome]
    running: bool
    pipeline: PipelineRunKind | None
    # A pending issue of any of these types on the latest run.
    issue_types: frozenset[str]
    # A running run's step, as `pipeline_runs.status` stores it; read only with `running`.
    step: str | None


class CellKey(BaseModel):
    model_config = ConfigDict(frozen=True)

    jurisdiction_ocdid: str
    kind: PipelineRunKind


class OutcomeFact(BaseModel):
    """One pipeline's outcome for one jurisdiction, and the finished run started last that it reads."""

    jurisdiction_ocdid: str
    kind: PipelineRunKind
    outcome: PipelineOutcome
    latest_run_id: str | None
    latest_status: str | None
    latest_finished_at: datetime | None


class IssueFact(BaseModel):
    """A pending issue on one of a jurisdiction's runs."""

    jurisdiction_ocdid: str
    kind: PipelineRunKind
    pipeline_run_id: str
    issue_type: str


class CellIssue(BaseModel):
    pipeline_run_id: str
    issue_type: str
    # False for an issue still pending from a run before the latest; only the latest run's count.
    from_latest_run: bool


class JurisdictionRef(BaseModel):
    jurisdiction_ocdid: str
    jurisdiction_name: str
    state: str


class RunFact(BaseModel):
    """A run in flight for one jurisdiction."""

    pipeline_run_id: str
    jurisdiction_ocdid: str
    kind: PipelineRunKind
    status: str
    progress: int | None
    created_at: datetime


class PipelineCell(BaseModel):
    kind: PipelineRunKind
    # The run in flight, for its progress and its cancel; None unless running.
    pipeline_run_id: str | None
    status: str | None
    progress: int | None
    started_at: datetime | None
    outcome: PipelineOutcome
    latest_run_id: str | None
    latest_status: str | None
    latest_finished_at: datetime | None
    # Pending issues, the latest run's first, then each set by weight.
    issues: list[CellIssue]


class JurisdictionPipelines(BaseModel):
    jurisdiction_ocdid: str
    jurisdiction_name: str
    state: str
    cells: list[PipelineCell]


class OutcomeCount(BaseModel):
    outcome: PipelineOutcome
    count: int


class StepCount(BaseModel):
    step: str
    count: int


class PipelineFlowStep(BaseModel):
    kind: PipelineRunKind
    running: int
    outcomes: list[OutcomeCount]
    # Every step the pipeline has, in declaration order, then any other status a run holds.
    running_steps: list[StepCount]


class PipelineFlow(BaseModel):
    steps: list[PipelineFlowStep]
    # Active jurisdictions with no run of any pipeline; left out of every step's outcome counts.
    never_run: int
