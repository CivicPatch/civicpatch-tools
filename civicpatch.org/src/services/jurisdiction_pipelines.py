"""Jurisdictions with a run in flight, each with its three pipelines side by side. Orchestration only."""

from core.jurisdiction_pipelines import jurisdiction_pipelines
from database.jurisdiction_pipelines import get_jurisdictions_with_runs_in_flight, get_run_facts
from schemas.jurisdiction_pipelines import JurisdictionPipelines


async def get_jurisdiction_pipelines_page(
    state_code: str | None, page: int, per_page: int
) -> tuple[list[JurisdictionPipelines], int]:
    jurisdictions, total = await get_jurisdictions_with_runs_in_flight(state_code, page, per_page)
    runs = await get_run_facts([jurisdiction.jurisdiction_ocdid for jurisdiction in jurisdictions])
    return [jurisdiction_pipelines(jurisdiction, runs) for jurisdiction in jurisdictions], total
