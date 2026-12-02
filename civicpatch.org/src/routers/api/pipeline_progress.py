"""What runs where: jurisdictions with a run in flight, by pipeline, and the per-pipeline flow counts.

Mounted ahead of the pipeline runs router, at the same prefix, so these literal paths win."""

import math
from typing import Optional

from fastapi import APIRouter, Depends

from lib.auth import require_route_access
from schemas.common import Identity, RouteCategory, UserRole
from services.jurisdiction_pipelines import get_jurisdiction_pipelines_page
from services.pipeline_flow import get_pipeline_flow


def get_router() -> APIRouter:
    router = APIRouter()

    @router.get(
        "/by_jurisdiction",
        summary="Jurisdictions with a run in flight, each with its three pipelines side by side",
    )
    async def get_runs_by_jurisdiction_endpoint(
        state_code: Optional[str] = None,
        page: int = 1,
        per_page: int = 25,
        _: Identity = Depends(require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.CONTRIBUTORS)),
    ):
        rows, total = await get_jurisdiction_pipelines_page(state_code, page, per_page)
        return {
            "data": [row.model_dump(mode="json") for row in rows],
            "total": total,
            "page": page,
            "per_page": per_page,
            "total_pages": math.ceil(total / per_page) if total else 1,
        }

    @router.get(
        "/flow",
        summary="Per pipeline, in run order: runs in flight, places due, open issues",
    )
    async def get_pipeline_flow_endpoint(
        state_code: Optional[str] = None,
        _: Identity = Depends(require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.CONTRIBUTORS)),
    ):
        steps = await get_pipeline_flow(state_code)
        return {"data": [step.model_dump(mode="json") for step in steps]}

    return router
