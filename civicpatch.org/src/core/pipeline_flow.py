"""One pipeline's step in the flow: its runs in flight by step, in order. Pure."""

from enum import StrEnum

from schemas.jurisdiction_pipelines import OutcomeCount, PipelineFlowStep, StepCount
from shared.utils.pipeline_steps import GoverningLawCollectorStep, OrganizationsCollectorStep, PeopleCollectorStep
from shared.utils.statuses import TERMINAL_PIPELINE_RUN_STATUSES, PipelineRunKind, PipelineRunStatus

# What a run in flight stores before its own steps start: the shared lifecycle less its ends.
_BEFORE_STEPS = [status for status in PipelineRunStatus if status not in TERMINAL_PIPELINE_RUN_STATUSES]

_STEPS: dict[PipelineRunKind, type[StrEnum]] = {
    PipelineRunKind.GOVERNING_LAW_COLLECTOR: GoverningLawCollectorStep,
    PipelineRunKind.ORGANIZATIONS_COLLECTOR: OrganizationsCollectorStep,
    PipelineRunKind.PEOPLE_COLLECTOR: PeopleCollectorStep,
}


def step_order(kind: PipelineRunKind) -> list[str]:
    """Declaration order: a pipeline's graph can branch, so this is a reading order, not the run order."""
    order = [status.value for status in _BEFORE_STEPS]
    for step in _STEPS[kind]:
        order.append(step.value)
    return order


def running_steps(kind: PipelineRunKind, counts: dict[str, int]) -> list[StepCount]:
    """Every step the pipeline has, zero or not, then any other status a run holds, by name."""
    known = step_order(kind)
    steps = [StepCount(step=step, count=counts.get(step, 0)) for step in known]
    for step in sorted(counts):
        if step not in known:
            steps.append(StepCount(step=step, count=counts[step]))
    return steps


def flow_step(kind: PipelineRunKind, outcomes: list[OutcomeCount], by_step: dict[str, int]) -> PipelineFlowStep:
    """`running` is the sum of `running_steps`, so a step's bar is its share of the runs counted."""
    steps = running_steps(kind, by_step)
    running = 0
    for step in steps:
        running += step.count
    return PipelineFlowStep(kind=kind, running=running, outcomes=outcomes, running_steps=steps)
