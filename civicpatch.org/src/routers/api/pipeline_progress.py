"""What runs where and how it went: jurisdictions by outcome or run in flight, and the per-pipeline flow counts.

Mounted ahead of the pipeline runs router, at the same prefix, so these literal paths win."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, Query

from lib.auth import require_route_access
from schemas.common import Identity, RouteCategory, UserRole
from schemas.jurisdiction_pipelines import OutcomeFilter, PipelineOutcome
from services.jurisdiction_pipelines import get_jurisdiction_pipelines_page
from services.pipeline_flow import get_pipeline_flow
from shared.utils.statuses import PipelineRunKind


def get_router() -> APIRouter:
    router = APIRouter()

    @router.get(
        "/by_jurisdiction",
        summary="Jurisdictions with their three pipelines side by side, by outcome or by run in flight",
    )
    async def get_runs_by_jurisdiction_endpoint(
        *,
        state_code: Optional[str] = None,
        q: Optional[str] = Query(None, description="Part of a jurisdiction's name"),
        jurisdiction_ocdid: Optional[str] = Query(None, description="One jurisdiction only"),
        outcome: list[PipelineOutcome] = Query([], description="None picks every outcome"),
        running: bool = Query(False, description="Only runs in flight; overrides outcome and issue_type"),
        pipeline: Optional[PipelineRunKind] = None,
        issue_type: list[str] = Query([], description="A pending issue the latest run filed; none picks any"),
        step: Optional[str] = Query(None, description="With running: the step a run is on"),
        page: int = 1,
        per_page: int = 25,
        _: Identity = Depends(require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.CONTRIBUTORS)),
    ):
        picked = OutcomeFilter(
            state_code=state_code,
            name_query=q,
            jurisdiction_ocdid=jurisdiction_ocdid,
            outcomes=frozenset(outcome),
            running=running,
            pipeline=pipeline,
            issue_types=frozenset(issue_type),
            step=step,
        )
        rows, total = await get_jurisdiction_pipelines_page(picked, page, per_page)
        return {
            "data": [row.model_dump(mode="json") for row in rows],
            "total": total,
            "page": page,
            "per_page": per_page,
            "total_pages": math.ceil(total / per_page) if total else 1,
        }

    @router.get(
        "/flow",
        summary=(
            "Per pipeline, in run order: runs in flight, places due, outcomes and runs by step; "
            "never_run counts jurisdictions with no run at all"
        ),
    )
    async def get_pipeline_flow_endpoint(
        state_code: Optional[str] = None,
        _: Identity = Depends(require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.CONTRIBUTORS)),
    ):
        flow = await get_pipeline_flow(state_code)
        return {"data": [step.model_dump(mode="json") for step in flow.steps], "never_run": flow.never_run}

    return router
