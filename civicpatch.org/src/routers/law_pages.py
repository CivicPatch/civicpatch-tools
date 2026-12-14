import services.law_pages as law_pages_service
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from routers.frontend import require_page_permission
from schemas.law_pages import LawPage, PartRedirect

LAW_PAGE_TEMPLATE = "pages/law.html"


def get_router(templates: Jinja2Templates) -> APIRouter:
    router = APIRouter()
    maintainer = Depends(require_page_permission("can_write_config"))

    @router.get("/laws/{law_id}", response_class=HTMLResponse, include_in_schema=False)
    async def law_page(request: Request, law_id: str, user: dict = maintainer):
        try:
            page = await law_pages_service.get_law_page(law_id)
        except law_pages_service.UnknownLaw:
            raise HTTPException(status_code=404, detail="Law not found")
        if isinstance(page, PartRedirect):
            return RedirectResponse(page.href, status_code=status.HTTP_303_SEE_OTHER)
        return _render(templates, request, user, page)

    @router.get("/laws/{law_id}/parts/{part_id}", response_class=HTMLResponse, include_in_schema=False)
    async def part_page(request: Request, law_id: str, part_id: str, user: dict = maintainer):
        try:
            page = await law_pages_service.get_part_page(law_id, part_id)
        except law_pages_service.UnknownLaw:
            raise HTTPException(status_code=404, detail="Part not found")
        return _render(templates, request, user, page)

    return router


def _render(templates: Jinja2Templates, request: Request, user: dict, page: LawPage) -> HTMLResponse:
    return templates.TemplateResponse(LAW_PAGE_TEMPLATE, {"request": request, "user": user, "page": page})
