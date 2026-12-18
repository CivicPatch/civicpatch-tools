from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from converters.page import FetchedPage
from runners.pipeline01_governing_law_collector.schemas import LawParts, ReadPage, ZippedPart
from runners.pipeline01_governing_law_collector.transitions import main
from shared.schemas import LawKind, SavedLaw
from shared.utils.law_zip import LawZipEntry

pytestmark = pytest.mark.unit

_HOST = "https://gc.nh.gov/rsa/html"
_STATUTE = SavedLaw(id="statute", jurisdiction_ocdid="ocd-jurisdiction/country:us/state:nh/government", kind=LawKind.STATUTE, url=f"{_HOST}/toc.htm")


def _zipped(chapter: str) -> ZippedPart:
    url = f"{_HOST}/{chapter}.htm"
    entry = LawZipEntry(paths=(f"{chapter}.htm",), source_url=url, title="Title III", chapter=chapter, heading=chapter, form_of_government=False)
    page = FetchedPage(url=url, content_type="text/html", body=b"", by_browser=False)
    return ZippedPart(entry=entry, read=ReadPage(page=page, markdown=f"RSA {chapter}"))


def _api(store: AsyncMock) -> MagicMock:
    api = MagicMock()
    api.save_parts = AsyncMock(side_effect=lambda _client, _law_id, links, _run_id: [SavedLaw(id=f"part:{link.url}", jurisdiction_ocdid=_STATUTE.jurisdiction_ocdid, kind=LawKind.STATUTE, url=link.url) for link in links])
    api.store_law_version = store
    return api


@pytest.mark.asyncio
async def test_a_zips_parts_are_stored_and_answer_in_their_order():
    found = LawParts(law=_STATUTE, part_links=[], zipped=[_zipped(str(chapter)) for chapter in range(6)])
    store = AsyncMock(side_effect=lambda _client, law_id, *_: {"id": f"version:{law_id}"})

    with patch(f"{main.__name__}.civicpatch_api", _api(store)):
        stored = await main._stored_zip(found, "run-1", MagicMock())

    assert stored == [f"version:part:{_HOST}/{chapter}.htm" for chapter in range(6)]


@pytest.mark.asyncio
async def test_a_failed_store_fails_the_law():
    found = LawParts(law=_STATUTE, part_links=[], zipped=[_zipped("40"), _zipped("41"), _zipped("42")])
    refused = httpx.HTTPStatusError("refused", request=MagicMock(), response=MagicMock(status_code=500))

    def store(_client, law_id, *_):
        if law_id.endswith("41.htm"):
            raise refused
        return {"id": f"version:{law_id}"}

    with patch(f"{main.__name__}.civicpatch_api", _api(AsyncMock(side_effect=store))), pytest.raises(httpx.HTTPStatusError):
        await main._stored_zip(found, "run-1", MagicMock())
