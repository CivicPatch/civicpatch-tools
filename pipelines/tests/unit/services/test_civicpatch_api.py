
import httpx
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from services.civicpatch_api import (
    get_checked_law_version,
    save_parts,
    fetch_collector_config,
    get_extras_organizations_by_input_hash,
    get_document_file,
    get_law_version,
    get_organizations,
    get_role_config,
    get_roster_source_urls,
    patch_jurisdiction_extras,
    store_law_version,
)
from shared.schemas import (
    GovernmentForm,
    GoverningLawOrganizations,
    JurisdictionExtras,
    LawKind,
    LawPartLink,
    QuoteScope,
    RunFormSource,
    SavedLaw,
    Source,
    SourceExtras,
)

pytestmark = pytest.mark.unit

MODULE = "services.civicpatch_api"

_ENV = {"CIVICPATCH_ORG_URL": "https://civicpatch.org"}
_OCDID = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"


def _response(data: dict | list | None) -> MagicMock:
    response = MagicMock()
    response.json.return_value = {"data": data}
    response.raise_for_status = MagicMock()
    return response


@pytest.mark.asyncio
async def test_the_role_config_is_asked_for_by_the_jurisdictions_level_and_state():
    client = AsyncMock()
    client.get.return_value = _response({"roles": []})
    with (
        patch(f"{MODULE}.get_env_vars", return_value={**_ENV, "SERVICE_API_KEY": "key"}),
        patch(f"{MODULE}.httpx.AsyncClient") as client_class,
    ):
        client_class.return_value.__aenter__.return_value = client
        await get_role_config(MagicMock(), _OCDID)

    client.get.assert_awaited_once_with(
        "https://civicpatch.org/api/v1/roles", params={"level": "local", "state": "wa"}
    )


def _post(post_id: str, organization_id: str) -> dict:
    return {
        "id": post_id,
        "jurisdiction_ocdid": _OCDID,
        "organization_id": organization_id,
        "role_id": "mayor",
        "division_ocdid": "ocd-division/country:us/state:wa/place:seattle",
        "label": "Mayor",
        "role_label": "Mayor",
        "meta_headcount": 1,
    }


@pytest.mark.asyncio
async def test_get_organizations_reads_the_organizations_endpoint():
    """Posts move under the organization that holds them (civicpatch.org's own routes) — a
    per-jurisdiction posts endpoint no longer exists, and hitting it 404s in production."""
    client = MagicMock()
    client.get = AsyncMock(return_value=_response({"organizations": []}))

    with patch(f"{MODULE}.get_env_vars", return_value=_ENV):
        await get_organizations(client, MagicMock(), _OCDID)

    client.get.assert_awaited_once_with(
        f"https://civicpatch.org/api/v1/organizations/{_OCDID}"
    )


@pytest.mark.asyncio
async def test_get_organizations_keeps_each_bodys_posts_under_it():
    client = MagicMock()
    client.get = AsyncMock(
        return_value=_response(
            {
                "organizations": [
                    {
                        "id": "mayor-office",
                        "name": "Office of the Mayor",
                        "url": None,
                        "sort_order": 0,
                        "meta_is_default": True,
                        "posts": [_post("p1", "mayor-office")],
                    },
                    {
                        "id": "council",
                        "name": "City Council",
                        "url": None,
                        "sort_order": 1,
                        "meta_is_default": False,
                        "posts": [_post("p2", "council"), _post("p3", "council")],
                    },
                ]
            }
        )
    )

    with patch(f"{MODULE}.get_env_vars", return_value=_ENV):
        organizations = await get_organizations(client, MagicMock(), _OCDID)

    assert [(o.name, o.meta_is_default, [p.id for p in o.posts]) for o in organizations] == [
        ("Office of the Mayor", True, ["p1"]),
        ("City Council", False, ["p2", "p3"]),
    ]


@pytest.mark.asyncio
async def test_a_law_checked_today_answers_its_version_and_none_means_fetch():
    client = MagicMock()
    client.get = AsyncMock(side_effect=[_response({"id": "row-1"}), _response(None)])

    with patch(f"{MODULE}.get_env_vars", return_value=_ENV):
        checked = await get_checked_law_version(client, "law-1")
        unchecked = await get_checked_law_version(client, "law-2")

    assert (checked, unchecked) == ({"id": "row-1"}, None)
    assert client.get.await_args_list[0].args == ("https://civicpatch.org/api/v1/laws/law-1/versions/checked",)


@pytest.mark.asyncio
async def test_a_laws_table_of_contents_is_saved_as_its_parts_in_order():
    saved = SavedLaw(
        id="part-1", jurisdiction_ocdid=_OCDID, kind=LawKind.CODE, url="https://x.gov/code/ch1", name="Chapter 1", sort_order=1,
        pipeline_run_id="run-1", part_of_law_id="law-1",
    )
    client = MagicMock()
    client.put = AsyncMock(return_value=_response([saved.model_dump(mode="json")]))

    with patch(f"{MODULE}.get_env_vars", return_value=_ENV):
        answer = await save_parts(client, "law-1", [LawPartLink(url="https://x.gov/code/ch1", name="Chapter 1")], "run-1")

    client.put.assert_awaited_once_with(
        "https://civicpatch.org/api/v1/laws/law-1/parts",
        json={"parts": [{"url": "https://x.gov/code/ch1", "name": "Chapter 1", "form_of_government": None}], "pipeline_run_id": "run-1"},
    )
    assert answer == [saved]


@pytest.mark.asyncio
async def test_a_law_version_is_stored_with_its_file_on_its_law_and_read_back_by_id():
    row = {"id": "row-1", "law_id": "law-1", "source_url": "https://x.gov/charter", "kind": "charter", "text_blob_id": "blob-1"}
    client = MagicMock()
    client.post = AsyncMock(return_value=_response(row))
    client.get = AsyncMock(return_value=_response({**row, "text": "§ 1."}))

    with patch(f"{MODULE}.get_env_vars", return_value=_ENV):
        stored = await store_law_version(client, "law-1", "https://x.gov/charter", "§ 1.", b"%PDF-1.7", "application/pdf", "run-1")
        found = await get_law_version(client, MagicMock(), "row-1")

    client.post.assert_awaited_once_with(
        "https://civicpatch.org/api/v1/laws/law-1/versions",
        data={"source_url": "https://x.gov/charter", "text": "§ 1.", "pipeline_run_id": "run-1"},
        files={"file": ("law_version", b"%PDF-1.7", "application/pdf")},
    )
    client.get.assert_awaited_once_with("https://civicpatch.org/api/v1/law_versions/row-1")
    assert stored == row
    assert found["text"] == "§ 1."


@pytest.mark.asyncio
async def test_an_answer_read_from_the_same_inputs_is_asked_for_by_its_hash():
    stored = {"posts": [], "extras": {"newest_law_version_seen_at": "2026-10-21T00:00:00Z", "input_hash": "7c21"}}
    client = MagicMock()
    client.get = AsyncMock(return_value=_response(stored))

    with patch(f"{MODULE}.get_env_vars", return_value=_ENV):
        found = await get_extras_organizations_by_input_hash(client, MagicMock(), "run-1", "7c21")

    client.get.assert_awaited_once_with("https://civicpatch.org/api/v1/pipeline_runs/run-1/extras_organizations/7c21")
    assert found == GoverningLawOrganizations.model_validate(stored)


@pytest.mark.asyncio
async def test_no_answer_read_from_the_same_inputs_is_none():
    missing = MagicMock()
    missing.status_code = 404
    client = MagicMock()
    client.get = AsyncMock(return_value=missing)

    with patch(f"{MODULE}.get_env_vars", return_value=_ENV):
        assert await get_extras_organizations_by_input_hash(client, MagicMock(), "run-1", "7c21") is None


@pytest.mark.asyncio
async def test_the_collector_asks_for_its_config_and_patches_in_what_it_found():
    quote = Source(url="https://stowe.gov/charter", note="a Selectboard", extras=SourceExtras(law_version_id="v-1", matched_in=QuoteScope.SENTENCE))
    found = JurisdictionExtras(
        extras_government_form=GovernmentForm.OPEN_TOWN_MEETING,
        extras_government_form_source=RunFormSource(pipeline_run_id="run-1", quote=quote),
    )
    config_response = MagicMock()
    config_response.json.return_value = {"name": "Stowe town", "law_versions": [], "pipeline_run_cap_usd": None}
    config_response.raise_for_status = MagicMock()
    client = MagicMock()
    client.get = AsyncMock(return_value=config_response)
    client.patch = AsyncMock(return_value=_response({}))

    with patch(f"{MODULE}.get_env_vars", return_value=_ENV):
        config = await fetch_collector_config(client, MagicMock(), "run-1")
        await patch_jurisdiction_extras(client, _OCDID, found)

    client.get.assert_awaited_once_with("https://civicpatch.org/api/v1/pipeline_runs/run-1/collector_config")
    assert config["name"] == "Stowe town"
    # Only the field set is sent: the PATCH leaves the jurisdiction's other fields alone.
    client.patch.assert_awaited_once_with(
        f"https://civicpatch.org/api/v1/jurisdictions/{_OCDID}",
        json={
            "extras_government_form": "open_town_meeting",
            "extras_government_form_source": found.model_dump(mode="json")["extras_government_form_source"],
        },
    )


@pytest.mark.asyncio
async def test_a_read_on_a_connection_closed_during_a_long_llm_call_is_retried():
    client = MagicMock()
    client.get = AsyncMock(side_effect=[httpx.ReadError("closed"), _response([{"urls": ["https://x.gov/board"]}])])

    with patch(f"{MODULE}.get_env_vars", return_value=_ENV), patch("utils.request_utils.asyncio.sleep", new=AsyncMock()):
        urls = await get_roster_source_urls(client, MagicMock(), _OCDID)

    assert urls == ["https://x.gov/board"]
    assert client.get.await_count == 2


@pytest.mark.asyncio
async def test_a_read_cp_org_refuses_is_not_retried():
    refused = _response([])
    refused.raise_for_status = MagicMock(side_effect=httpx.HTTPStatusError("422", request=MagicMock(), response=MagicMock()))
    client = MagicMock()
    client.get = AsyncMock(return_value=refused)

    with patch(f"{MODULE}.get_env_vars", return_value=_ENV), pytest.raises(httpx.HTTPStatusError):
        await get_roster_source_urls(client, MagicMock(), _OCDID)

    assert client.get.await_count == 1


@pytest.mark.asyncio
async def test_an_uploaded_file_is_read_back_as_stored_with_its_content_type():
    pdf = b"%PDF-1.4 the charter"
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        return httpx.Response(200, content=pdf, headers={"content-type": "application/pdf"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as client:
        with patch(f"{MODULE}.get_env_vars", return_value=_ENV):
            file = await get_document_file(client, "document-1")

    assert asked == ["https://civicpatch.org/api/v1/documents/document-1/file"]
    assert (file.body, file.content_type) == (pdf, "application/pdf")
