from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

import services.law_versions as law_versions_service
import services.laws as laws_service
from lib.auth import get_optional_user
from routers.api import law_versions as law_versions_router
from schemas.common import Identity, UserRole
from services.law_versions import LawVersionNotFound, LawVersionText, NotPlainText, UnknownLaw
from shared.schemas import LawKind, LawPartLink, LawVersion, SavedLaw

pytestmark = pytest.mark.unit

OCDID = "ocd-jurisdiction/country:us/state:vt/place:stowe/government"
URL = "/laws/law-1/versions"
_SOURCE_URL = "https://legislature.vermont.gov/statutes/fullchapter/24APPENDIX/153"
_SEEN = datetime(2026, 10, 18, tzinfo=timezone.utc)
_PAGE = LawVersion(
    id="row-1", law_id="law-1", kind=LawKind.CHARTER, source_url=_SOURCE_URL, text_blob_id="blob-1",
    file_blob_id="blob-2", first_seen_at=_SEEN, last_checked_at=_SEEN, pipeline_run_id="run-1", uploaded_by_user_id=None, form_of_government=None,
)
_BODY = {"source_url": _SOURCE_URL, "text": "§ 1.", "pipeline_run_id": "run-1"}
_FILE = {"file": ("153", b"<html>\xc2\xa7 1.</html>", "text/html")}


def _contributor():
    return Identity(
        type="session", provider="github", provider_user_id="u4",
        email="c@x.com", role=UserRole.CONTRIBUTORS, user_id="user-321",
    )


def _maintainer():
    return Identity(
        type="session", provider="github", provider_user_id="u5",
        email="m@x.com", role=UserRole.MAINTAINERS, user_id="user-555",
    )


def _service_key():
    return Identity(type="service_api_key", provider="system", provider_user_id="service_api_key", email=None)


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(law_versions_router.get_router(), prefix="")
    return TestClient(app)


def _post(client, identity, raises=None):
    client.app.dependency_overrides[get_optional_user] = identity
    with patch.object(law_versions_service, "store_law_version", new=AsyncMock(return_value=_PAGE, side_effect=raises)) as store:
        response = client.post(URL, data=_BODY, files=_FILE)
    return response, store


def test_the_collector_stores_a_version_with_its_file_on_its_law_and_gets_its_row(client):
    response, store = _post(client, _service_key)

    assert response.status_code == 200, response.text
    assert response.json() == {"data": _PAGE.model_dump(mode="json")}
    store.assert_awaited_once_with("law-1", _SOURCE_URL, "§ 1.", b"<html>\xc2\xa7 1.</html>", "text/html", "run-1")


def test_html_is_422_and_an_unknown_law_404(client):
    assert _post(client, _service_key, raises=NotPlainText())[0].status_code == 422
    assert _post(client, _service_key, raises=UnknownLaw("law-1"))[0].status_code == 404


def test_a_maintainer_reads_a_version_back_a_contributor_may_not_and_a_missing_one_is_404(client):
    client.app.dependency_overrides[get_optional_user] = _contributor
    assert client.get("/law_versions/row-1").status_code == 403
    client.app.dependency_overrides[get_optional_user] = _maintainer
    found = LawVersionText(version=_PAGE, text="§ 1.")
    with patch.object(law_versions_service, "read_law_version", new=AsyncMock(return_value=found)):
        assert client.get("/law_versions/row-1").json() == {"data": {**_PAGE.model_dump(mode="json"), "text": "§ 1."}}
    with patch.object(law_versions_service, "read_law_version", new=AsyncMock(side_effect=LawVersionNotFound("x"))):
        assert client.get("/law_versions/x").status_code == 404


def test_a_body_without_its_run_or_its_file_is_422(client):
    client.app.dependency_overrides[get_optional_user] = _service_key
    assert client.post(URL, data={"source_url": _SOURCE_URL, "text": "§ 1."}, files=_FILE).status_code == 422
    assert client.post(URL, data=_BODY).status_code == 422


def test_the_public_can_neither_store_nor_read(client):
    client.app.dependency_overrides[get_optional_user] = lambda: None
    assert client.post(URL, data=_BODY, files=_FILE).status_code == 403
    assert client.get("/law_versions/row-1").status_code == 403


def test_a_version_checked_today_is_answered_and_none_means_fetch(client):
    client.app.dependency_overrides[get_optional_user] = _service_key
    with patch.object(law_versions_service, "get_checked_law_version", new=AsyncMock(return_value=_PAGE)) as checked:
        assert client.get(f"{URL}/checked").json() == {"data": _PAGE.model_dump(mode="json")}
    checked.assert_awaited_once_with("law-1")
    with patch.object(law_versions_service, "get_checked_law_version", new=AsyncMock(return_value=None)):
        assert client.get(f"{URL}/checked").json() == {"data": None}
    with patch.object(law_versions_service, "get_checked_law_version", new=AsyncMock(side_effect=UnknownLaw("law-1"))):
        assert client.get(f"{URL}/checked").status_code == 404


def test_a_laws_parts_are_saved_as_listed_and_an_unknown_law_is_404(client):
    client.app.dependency_overrides[get_optional_user] = _service_key
    part = SavedLaw(
        id="part-1", jurisdiction_ocdid=OCDID, kind=LawKind.CHARTER, url=_SOURCE_URL, name="Article 1", sort_order=1, part_of_law_id="law-1", pipeline_run_id="run-1"
    )
    listed = {"url": _SOURCE_URL, "name": "Article 1"}
    body = {"parts": [listed], "pipeline_run_id": "run-1"}
    with patch.object(laws_service, "save_parts", new=AsyncMock(return_value=[part])) as save:
        response = client.put("/laws/law-1/parts", json=body)
    assert response.json() == {"data": [part.model_dump(mode="json")]}
    save.assert_awaited_once_with("law-1", [LawPartLink(url=_SOURCE_URL, name="Article 1")], "run-1")
    with patch.object(laws_service, "save_parts", new=AsyncMock(side_effect=laws_service.UnknownLaw("x"))):
        assert client.put("/laws/x/parts", json=body).status_code == 404
    assert client.put("/laws/law-1/parts", json={**body, "parts": [{"url": "file:///etc"}]}).status_code == 422
    assert client.put("/laws/law-1/parts", json={**body, "parts": [listed, listed]}).status_code == 422
