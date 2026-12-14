from unittest.mock import AsyncMock, patch

import pytest
import services.law_pages as law_pages_service
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.testclient import TestClient
from frontend.vite import vite_asset, vite_css
from lib.auth import get_optional_user
from routers import law_pages as law_pages_router
from routers.frontend import register_page_redirects
from schemas.common import Identity, UserRole
from schemas.law_pages import LawPage, PageLink, PartRedirect, RailEntry, RenderedText

pytestmark = pytest.mark.unit

_CHAPTER_1 = PageLink(label="Chapter 1. General Provisions", href="/laws/law-1/parts/part-1")
_CHAPTER_5 = PageLink(label="Chapter 5. Administration", href="/laws/law-1/parts/part-2")
_PART_PAGE = LawPage(
    title=_CHAPTER_1.label,
    breadcrumb=[PageLink(label="home", href="/"), PageLink(label="Nashua", href="/ocd-x#laws"), PageLink(label="Code library", href="/laws/law-1"), _CHAPTER_1],
    meta="Code library, part 1 of 2, read 10 dec 2026",
    source=PageLink(label="ecode360.com", href="https://ecode360.com/print/NA2698?guid=1"),
    parts=[RailEntry(link=_CHAPTER_1, current=True), RailEntry(link=_CHAPTER_5, current=False)],
    text=RenderedText(body_html="<h2 id='c1'>Chapter 1. General Provisions</h2><p>§ 1-1. Citation of Code.</p>", toc_html=""),
    previous=None,
    next=_CHAPTER_5,
)


def _person(role: UserRole) -> Identity:
    return Identity(type="session", provider="github", provider_user_id="u1", email="m@x.com", role=role, user_id="user-1", username="m")


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    templates = Jinja2Templates(directory="src/frontend/templates")
    templates.env.globals["vite_asset"] = lambda path: vite_asset(path, False)
    templates.env.globals["vite_css"] = lambda path: vite_css(path, False)
    app.include_router(law_pages_router.get_router(templates))
    register_page_redirects(app)
    app.mount("/frontend", StaticFiles(directory="src/frontend"), name="frontend")
    return TestClient(app, follow_redirects=False)


def test_a_maintainer_reads_a_part_beside_its_laws_other_parts(client):
    client.app.dependency_overrides[get_optional_user] = lambda: _person(UserRole.MAINTAINERS)
    with patch.object(law_pages_service, "get_part_page", new=AsyncMock(return_value=_PART_PAGE)) as get_page:
        response = client.get("/laws/law-1/parts/part-1")

    get_page.assert_awaited_once_with("law-1", "part-1")
    assert response.status_code == 200
    assert "§ 1-1. Citation of Code." in response.text
    assert 'href="/laws/law-1/parts/part-1" class="blog-post__toc-link--active" aria-current="page"' in response.text
    assert 'rail-filters__label">Code library</summary>' in response.text
    assert f'<a href="{_CHAPTER_5.href}">{_CHAPTER_5.label} &gt;</a>' in response.text


def test_a_law_with_parts_opens_on_its_first_part(client):
    client.app.dependency_overrides[get_optional_user] = lambda: _person(UserRole.MAINTAINERS)
    with patch.object(law_pages_service, "get_law_page", new=AsyncMock(return_value=PartRedirect(href=_CHAPTER_1.href))):
        response = client.get("/laws/law-1")

    assert response.status_code == 303
    assert response.headers["location"] == _CHAPTER_1.href


def test_a_contributor_is_turned_away_from_a_laws_page(client):
    client.app.dependency_overrides[get_optional_user] = lambda: _person(UserRole.CONTRIBUTORS)
    with patch.object(law_pages_service, "get_law_page", new=AsyncMock()) as get_page:
        response = client.get("/laws/law-1")

    assert response.status_code == 303
    get_page.assert_not_awaited()


def test_an_unknown_law_or_part_is_404(client):
    client.app.dependency_overrides[get_optional_user] = lambda: _person(UserRole.MAINTAINERS)
    with patch.object(law_pages_service, "get_law_page", new=AsyncMock(side_effect=law_pages_service.UnknownLaw("x"))):
        assert client.get("/laws/x").status_code == 404
    with patch.object(law_pages_service, "get_part_page", new=AsyncMock(side_effect=law_pages_service.UnknownLaw("y"))):
        assert client.get("/laws/x/parts/y").status_code == 404
