from runners.engine import Transitions
from shared.utils.pipeline_steps import OrganizationsCollectorStep
from shared.utils.statuses import PipelineRunStatus

# An organizations_collector run's whole life. civicpatch.org owns the two ends before INIT.
ORGANIZATIONS_COLLECTOR_TRANSITIONS: Transitions = {
    PipelineRunStatus.PENDING: frozenset({PipelineRunStatus.RUNNING}),
    PipelineRunStatus.RUNNING: frozenset({PipelineRunStatus.INIT}),
    PipelineRunStatus.INIT: frozenset({OrganizationsCollectorStep.SELECT_SECTIONS}),
    OrganizationsCollectorStep.SELECT_SECTIONS: frozenset({
        OrganizationsCollectorStep.FIND_RULES,
        # No law version to read, or another place's answer to the same law and questions copied.
        OrganizationsCollectorStep.WRITE,
    }),
    OrganizationsCollectorStep.FIND_RULES: frozenset({
        # The form is not set and the config allows more than one.
        OrganizationsCollectorStep.CHOOSE_FORM,
        OrganizationsCollectorStep.EXTRACT,
    }),
    OrganizationsCollectorStep.CHOOSE_FORM: frozenset({
        OrganizationsCollectorStep.EXTRACT,
        OrganizationsCollectorStep.WRITE,
    }),
    OrganizationsCollectorStep.EXTRACT: frozenset({OrganizationsCollectorStep.VERIFY}),
    OrganizationsCollectorStep.VERIFY: frozenset({
        OrganizationsCollectorStep.WRITE,
        # Claims that failed every rung, and asks no answer came back for, are asked again.
        OrganizationsCollectorStep.EXTRACT,
    }),
    OrganizationsCollectorStep.WRITE: frozenset({PipelineRunStatus.SUCCESS}),
    PipelineRunStatus.SEND_ERROR: frozenset({PipelineRunStatus.ERROR}),
    PipelineRunStatus.SUCCESS: frozenset(),
    PipelineRunStatus.ERROR: frozenset(),
    PipelineRunStatus.CANCELLED: frozenset(),
    PipelineRunStatus.RESOLVED: frozenset(),
}
