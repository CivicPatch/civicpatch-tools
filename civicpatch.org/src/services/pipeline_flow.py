"""Per pipeline: runs in flight, places due, open issues. Orchestration only."""

from core.jurisdiction_pipelines import PIPELINE_ORDER
from database.jurisdictions import get_states
from database.pipeline_flow import count_open_issues_by_kind, count_runs_in_flight_by_kind
from schemas.jurisdiction_pipelines import PipelineFlowStep
from services.pipeline_settings import candidates_due


async def get_pipeline_flow(state_code: str | None) -> list[PipelineFlowStep]:
    """Due is the same rule the state rows count (`candidates_due`), summed over the states asked for."""
    states = [state_code.lower()] if state_code else await get_states()
    running = await count_runs_in_flight_by_kind(state_code)
    open_issues = await count_open_issues_by_kind(state_code)
    steps: list[PipelineFlowStep] = []
    for kind in PIPELINE_ORDER:
        due = 0
        for state in states:
            due += await candidates_due(state, kind)
        steps.append(
            PipelineFlowStep(
                kind=kind,
                running=running.get(kind, 0),
                due=due,
                open_issues=open_issues.get(kind, 0),
            )
        )
    return steps
