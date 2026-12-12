"""A law's uploaded file over HTTP: a maintainer uploads and removes it, and the collectors' service key reads it back
with its content type."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import main
import services.law_uploads as law_uploads_service
import services.laws as laws_service
from database.law_upload_links import ValidLink
from lib.auth import get_optional_user
from routers.api import law_uploads as law_uploads_router
from routers.api import laws as laws_router
from routers.api.pipeline_runs import DISPATCH_MODE
from schemas.common import Identity, UserRole
from shared.schemas import LawUpload

pytestmark = pytest.mark.unit

OCDID = "ocd-jurisdiction/country:us/state:me/place:bar_harbor/government"
UPLOAD_URL = f"/jurisdictions/{OCDID}/laws/row-1/upload"
FILE_URL = "/law-uploads/upload-1/file"
PDF = b"%PDF-1.4 the charter"
UPLOADED = law_uploads_service.UploadedLaw(
    upload=LawUpload(
        id="upload-1",
        law_id="row-1",
        url="https://library.municode.com/me/bar_harbor",
        file_blob_id="blob-1",
        uploaded_by_user_id="user-789",
        created_at=datetime(2026, 12, 10, tzinfo=timezone.utc),
    ),
    pipeline_run_id=None,
)


def _person(role: UserRole):
    return lambda: Identity(type="session", provider="github", provider_user_id="u3", email="m@x.com", role=role, user_id="user-789")


def _service_key():
    return Identity(type="service_api_key", provider="system", provider_user_id="service_api_key", email=None)


@pytest.fixture
def client():
    app = FastAPI()
    # The laws router too, as in main.py: its DELETE of a law must not take an upload's.
    app.include_router(laws_router.get_router())
    app.include_router(law_uploads_router.get_router())
    return TestClient(app)


def _send(client: TestClient):
    return client.post(UPLOAD_URL, files={"file": ("charter.pdf", PDF, "application/pdf")})


def test_a_maintainers_upload_is_theirs_for_the_paths_law_and_answers_the_upload(client):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    with patch.object(law_uploads_service, "upload_law", new=AsyncMock(return_value=UPLOADED)) as upload:
        response = _send(client)

    assert response.status_code == 200, response.text
    assert response.json() == {"data": UPLOADED.model_dump(mode="json")}
    upload.assert_awaited_once_with(OCDID, "row-1", PDF, "application/pdf", "user-789", DISPATCH_MODE)


@pytest.mark.parametrize(
    "error,status",
    [
        (law_uploads_service.EmptyFile(), 422),
        (law_uploads_service.PartOfALaw("a part"), 422),
        (law_uploads_service.UnknownLaw("No law row-1"), 404),
        (law_uploads_service.UnknownJurisdiction(OCDID), 404),
    ],
)
def test_each_refusal_of_an_upload_has_its_status(client, error, status):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    with patch.object(law_uploads_service, "upload_law", new=AsyncMock(side_effect=error)):
        response = _send(client)

    assert response.status_code == status


def test_removing_an_upload_leaves_the_law(client):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    with patch.object(law_uploads_service, "remove_law_upload", new=AsyncMock()) as remove, patch.object(
        laws_service, "remove_law", new=AsyncMock()
    ) as remove_law:
        response = client.delete(UPLOAD_URL)

    assert response.json() == {"data": None}
    remove.assert_awaited_once_with(OCDID, "row-1", "user-789")
    remove_law.assert_not_awaited()


def test_removing_when_no_file_was_uploaded_is_a_404(client):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    with patch.object(law_uploads_service, "remove_law_upload", new=AsyncMock(side_effect=law_uploads_service.NoUpload("none"))):
        response = client.delete(UPLOAD_URL)

    assert response.status_code == 404


@pytest.mark.parametrize("caller", [_service_key, _person(UserRole.CONTRIBUTORS)])
@pytest.mark.parametrize(
    "service_function,method,files",
    [("upload_law", "POST", {"file": ("charter.pdf", PDF, "application/pdf")}), ("remove_law_upload", "DELETE", None)],
)
def test_only_a_maintainer_reaches_the_upload_service(client, caller, service_function, method, files):
    client.app.dependency_overrides[get_optional_user] = caller
    with patch.object(law_uploads_service, service_function, new=AsyncMock()) as called:
        response = client.request(method, UPLOAD_URL, files=files)

    assert response.status_code == 403
    called.assert_not_awaited()


def test_the_collector_reads_the_file_as_uploaded(client):
    client.app.dependency_overrides[get_optional_user] = _service_key
    found = law_uploads_service.LawUploadFile(body=PDF, content_type="application/pdf")
    with patch.object(law_uploads_service, "read_law_upload_file", new=AsyncMock(return_value=found)):
        response = client.get(FILE_URL)

    assert response.status_code == 200
    assert (response.content, response.headers["content-type"]) == (PDF, "application/pdf")
    # A saved page is HTML: the browser must never render it on our origin.
    assert response.headers["content-disposition"] == "attachment"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_an_upload_that_is_gone_is_a_404(client):
    client.app.dependency_overrides[get_optional_user] = _service_key
    with patch.object(law_uploads_service, "read_law_upload_file", new=AsyncMock(side_effect=law_uploads_service.NoUpload("none"))):
        response = client.get(FILE_URL)

    assert response.status_code == 404


@pytest.mark.parametrize("caller", [lambda: None, _person(UserRole.CONTRIBUTORS), _person(UserRole.ADMINS)])
def test_only_the_service_key_reads_a_file(client, caller):
    client.app.dependency_overrides[get_optional_user] = caller
    with patch.object(law_uploads_service, "read_law_upload_file", new=AsyncMock()) as read:
        response = client.get(FILE_URL)

    assert response.status_code in (401, 403)
    read.assert_not_awaited()


def _chunks_past(limit: int):
    """A streamed body with no Content-Length, so the cap must count it as it arrives."""
    chunk = b"x" * (1024 * 1024)
    for _ in range(limit // len(chunk) + 1):
        yield chunk


def test_a_body_past_the_cap_is_refused_as_it_arrives_before_anything_is_stored():
    main.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    try:
        with patch.object(law_uploads_service, "upload_law", new=AsyncMock(return_value=UPLOADED)) as upload:
            response = TestClient(main.app).post(
                f"/api/v1{UPLOAD_URL}",
                content=_chunks_past(law_uploads_router.MAX_UPLOAD_BYTES),
                headers={"Content-Type": "multipart/form-data; boundary=x"},
            )
    finally:
        main.app.dependency_overrides.clear()

    assert response.status_code == 413
    upload.assert_not_awaited()


def test_an_upload_with_every_slot_taken_is_refused_before_anything_is_stored(monkeypatch):
    monkeypatch.setattr(law_uploads_router, "UPLOAD_SLOTS", 0)
    app = FastAPI()
    app.include_router(law_uploads_router.get_router())
    app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    with patch.object(law_uploads_service, "upload_law", new=AsyncMock(return_value=UPLOADED)) as upload:
        response = _send(TestClient(app))

    assert response.status_code == 429
    upload.assert_not_awaited()


LINK_URL = "/law-upload-links/link-1"
LINK = ValidLink(id="link-1", jurisdiction_ocdid=OCDID, law_id="row-1", created_by_user_id="user-789")


def _open_link():
    return patch.object(law_uploads_service, "get_law_upload_link", new=AsyncMock(return_value=LINK))


def test_a_file_sent_to_a_link_is_uploaded_with_its_token_and_label(client):
    with _open_link() as checked, patch.object(
        law_uploads_service, "upload_law_by_link", new=AsyncMock(return_value=UPLOADED)
    ) as upload:
        response = client.put(LINK_URL, content=PDF, headers={"Upload-Token": "tok-1", "Content-Type": "application/pdf"})

    assert response.status_code == 200
    assert response.json()["data"]["upload"]["id"] == "upload-1"
    checked.assert_awaited_once_with("link-1", "tok-1")
    upload.assert_awaited_once_with(LINK, "tok-1", PDF, "application/pdf", DISPATCH_MODE)


def test_a_file_sent_to_a_link_with_no_label_is_kept_as_unknown_bytes(client):
    with _open_link(), patch.object(
        law_uploads_service, "upload_law_by_link", new=AsyncMock(return_value=UPLOADED)
    ) as upload:
        client.put(LINK_URL, content=PDF, headers={"Upload-Token": "tok-1", "Content-Type": ""})

    assert upload.await_args.args[3] == "application/octet-stream"


def test_a_link_with_no_token_is_refused_before_anything_is_stored(client):
    with patch.object(law_uploads_service, "upload_law_by_link", new=AsyncMock()) as upload:
        response = client.put(LINK_URL, content=PDF)

    assert response.status_code == 422
    upload.assert_not_awaited()


def test_a_used_expired_or_unknown_link_is_one_404_that_names_none_of_them(client):
    refused = law_uploads_service.NoLink("No upload link link-1, or it was used, expired or given the wrong token")
    with patch.object(law_uploads_service, "get_law_upload_link", new=AsyncMock(side_effect=refused)):
        response = client.put(LINK_URL, content=PDF, headers={"Upload-Token": "guess"})

    assert response.status_code == 404
    assert "link-1" not in response.json()["detail"]


def test_a_wrong_token_is_refused_before_it_waits_for_a_slot(monkeypatch):
    monkeypatch.setattr(law_uploads_router, "UPLOAD_SLOTS", 0)
    app = FastAPI()
    app.include_router(law_uploads_router.get_router())
    refused = law_uploads_service.NoLink("wrong token")
    with patch.object(law_uploads_service, "get_law_upload_link", new=AsyncMock(side_effect=refused)), patch.object(
        law_uploads_service, "upload_law_by_link", new=AsyncMock()
    ) as upload:
        response = TestClient(app).put(LINK_URL, content=PDF, headers={"Upload-Token": "guess"})

    assert response.status_code == 404
    upload.assert_not_awaited()


def test_a_body_past_the_cap_sent_to_a_link_is_refused_as_it_arrives():
    with _open_link(), patch.object(
        law_uploads_service, "upload_law_by_link", new=AsyncMock(return_value=UPLOADED)
    ) as upload:
        response = TestClient(main.app).put(
            f"/api/v1{LINK_URL}",
            content=_chunks_past(law_uploads_router.MAX_UPLOAD_BYTES),
            headers={"Upload-Token": "tok-1"},
        )

    assert response.status_code == 413
    upload.assert_not_awaited()


def test_a_body_at_the_cap_sent_to_a_link_is_taken():
    with _open_link(), patch.object(
        law_uploads_service, "upload_law_by_link", new=AsyncMock(return_value=UPLOADED)
    ) as upload:
        response = TestClient(main.app).put(
            f"/api/v1{LINK_URL}", content=b"x" * law_uploads_router.MAX_UPLOAD_BYTES, headers={"Upload-Token": "tok-1"}
        )

    assert response.status_code == 200
    assert len(upload.await_args.args[2]) == law_uploads_router.MAX_UPLOAD_BYTES
