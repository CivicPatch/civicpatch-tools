"""Jurisdictions by how their pipelines stand, each with its three pipelines side by side. Orchestration only."""

from core.jurisdiction_pipelines import jurisdiction_pipelines
from database.jurisdiction_pipelines import get_run_facts
from database.pipeline_outcomes import get_outcome_facts, get_outcome_page, get_pending_issue_facts
from schemas.jurisdiction_pipelines import JurisdictionPipelines, OutcomeFilter


async def get_jurisdiction_pipelines_page(
    outcome_filter: OutcomeFilter, page: int, per_page: int
) -> tuple[list[JurisdictionPipelines], int]:
    jurisdictions, total = await get_outcome_page(outcome_filter, page, per_page)
    ocdids = [jurisdiction.jurisdiction_ocdid for jurisdiction in jurisdictions]
    runs = await get_run_facts(ocdids)
    outcomes = await get_outcome_facts(ocdids)
    issues = await get_pending_issue_facts(ocdids)
    return [jurisdiction_pipelines(jurisdiction, runs, outcomes, issues) for jurisdiction in jurisdictions], total
