import pytest

from core.pipeline_flow import flow_step, running_steps, step_order
from shared.utils.pipeline_steps import OrganizationsCollectorStep
from shared.utils.statuses import PipelineRunKind, PipelineRunStatus

ORGANIZATIONS = PipelineRunKind.ORGANIZATIONS_COLLECTOR


@pytest.mark.unit
def test_steps_start_with_the_shared_lifecycle_then_the_pipelines_own():
    order = step_order(ORGANIZATIONS)
    assert order[0] == PipelineRunStatus.PENDING
    assert order[-len(OrganizationsCollectorStep):] == [step.value for step in OrganizationsCollectorStep]


@pytest.mark.unit
def test_every_step_is_listed_even_with_nothing_on_it():
    steps = running_steps(ORGANIZATIONS, {OrganizationsCollectorStep.VERIFY: 2})
    assert [step.step for step in steps] == step_order(ORGANIZATIONS)
    assert {step.step: step.count for step in steps}[OrganizationsCollectorStep.VERIFY] == 2


@pytest.mark.unit
def test_a_status_the_pipeline_does_not_declare_still_shows_last():
    steps = running_steps(ORGANIZATIONS, {"RENAMED_STEP": 1})
    assert (steps[-1].step, steps[-1].count) == ("RENAMED_STEP", 1)


@pytest.mark.unit
def test_a_flow_steps_running_is_the_sum_of_its_steps():
    by_step = {OrganizationsCollectorStep.VERIFY: 2, PipelineRunStatus.PENDING: 1, "RENAMED_STEP": 1}
    assert flow_step(ORGANIZATIONS, [], by_step).running == 4
