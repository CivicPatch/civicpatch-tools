"""Each jurisdiction's three pipelines side by side, from its runs. Pure."""

from collections.abc import Sequence

from schemas.jurisdiction_pipelines import (
    JurisdictionPipelines,
    JurisdictionRef,
    PipelineCell,
    PipelineStage,
    RunFact,
)
from shared.utils.statuses import PipelineRunKind

# The order the pipelines feed each other: the law, the organizations it sets up, the people in them.
PIPELINE_ORDER = (
    PipelineRunKind.GOVERNING_LAW_COLLECTOR,
    PipelineRunKind.ORGANIZATIONS_COLLECTOR,
    PipelineRunKind.PEOPLE_COLLECTOR,
)


def jurisdiction_pipelines(jurisdiction: JurisdictionRef, runs: Sequence[RunFact]) -> JurisdictionPipelines:
    cells: list[PipelineCell] = []
    earlier_running = False
    for kind in PIPELINE_ORDER:
        own = [
            run
            for run in runs
            if run.jurisdiction_ocdid == jurisdiction.jurisdiction_ocdid and run.kind == kind
        ]
        cell = pipeline_cell(kind, own, earlier_running=earlier_running)
        if cell.stage == PipelineStage.RUNNING:
            earlier_running = True
        cells.append(cell)
    return JurisdictionPipelines(
        jurisdiction_ocdid=jurisdiction.jurisdiction_ocdid,
        jurisdiction_name=jurisdiction.jurisdiction_name,
        state=jurisdiction.state,
        cells=cells,
    )


def pipeline_cell(kind: PipelineRunKind, runs: Sequence[RunFact], *, earlier_running: bool) -> PipelineCell:
    """`runs` are one pipeline's runs in flight and its last successful run, for one jurisdiction."""
    in_flight = [run for run in runs if run.finished_at is None]
    finished = [run.finished_at for run in runs if run.finished_at is not None]
    last_done_at = max(finished) if finished else None
    if in_flight:
        latest = max(in_flight, key=lambda run: run.created_at)
        return PipelineCell(
            kind=kind,
            stage=PipelineStage.RUNNING,
            pipeline_run_id=latest.pipeline_run_id,
            status=latest.status,
            progress=latest.progress,
            started_at=latest.created_at,
            last_done_at=last_done_at,
        )
    return PipelineCell(
        kind=kind,
        stage=_resting_stage(has_run=last_done_at is not None, earlier_running=earlier_running),
        pipeline_run_id=None,
        status=None,
        progress=None,
        started_at=None,
        last_done_at=last_done_at,
    )


def _resting_stage(*, has_run: bool, earlier_running: bool) -> PipelineStage:
    if earlier_running:
        return PipelineStage.WAITING
    if has_run:
        return PipelineStage.DONE
    return PipelineStage.NOT_RUN
