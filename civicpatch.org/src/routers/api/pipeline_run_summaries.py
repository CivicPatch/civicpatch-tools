"""Pipeline runs across every state, by the day they started. Signed-in, like the calendar that
reads them; a run's own details stay behind the maintainer-gated pipeline_runs routes."""

from datetime import date

from core.calendar_range import MONTH_PATTERN, day_range, month_range
from database import pipeline_run_summaries as db
from fastapi import APIRouter, Depends, Query
from lib.auth import require_route_access
from schemas.common import RouteCategory

MAX_DAY_PAGE = 200


def get_router() -> APIRouter:
    router = APIRouter(dependencies=[Depends(require_route_access(RouteCategory.AUTHENTICATED))])

    @router.get("/calendar")
    async def get_run_calendar_endpoint(month: str = Query(pattern=MONTH_PATTERN)):
        """Runs started each day of `month`, as `YYYY-MM`, per pipeline."""
        return {"data": await db.get_run_calendar(month_range(month))}

    @router.get("/days/{day}")
    async def get_run_day_endpoint(
        day: date,
        limit: int = Query(50, ge=1, le=MAX_DAY_PAGE),
        offset: int = Query(0, ge=0),
    ):
        """The runs started on `day`, oldest first."""
        return {"data": await db.get_run_day(day_range(day), limit, offset)}

    return router
