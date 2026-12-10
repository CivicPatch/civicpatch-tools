"""Per pipeline: outcomes and runs in flight by step. Orchestration only."""

from core.jurisdiction_pipelines import PIPELINE_ORDER
from core.pipeline_flow import flow_step
from database.pipeline_outcomes import (
    count_never_run,
    count_outcomes_by_kind,
    count_running_by_step,
)
from schemas.jurisdiction_pipelines import PipelineFlow, PipelineFlowStep


async def get_pipeline_flow(state_code: str | None) -> PipelineFlow:
    outcomes = await count_outcomes_by_kind(state_code)
    by_step = await count_running_by_step(state_code)
    steps: list[PipelineFlowStep] = []
    for kind in PIPELINE_ORDER:
        steps.append(flow_step(kind, outcomes.get(kind, []), by_step.get(kind, {})))
    return PipelineFlow(steps=steps, never_run=await count_never_run(state_code))
