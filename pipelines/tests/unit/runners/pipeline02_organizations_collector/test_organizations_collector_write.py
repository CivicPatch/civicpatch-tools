"""WRITE: VERIFY's posts onto the jurisdiction, or nothing when no law was read."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from runners.pipeline02_organizations_collector.schemas import (
    OrganizationsCollectorConfig,
    OrganizationsCollectorContext,
    OrganizationsCollectorData,
    OrganizationsCollectorStep,
    RoleOutcomes,
)
from runners.pipeline02_organizations_collector.transitions.main import write
from shared.schemas import (
    GoverningLawPost,
    LawKind,
    LawVersion,
    QuoteScope,
    Source,
    SourceExtras,
)
from shared.utils.layered_config import ConfigFile, merged_config
from shared.utils.statuses import PipelineRunStatus

pytestmark = pytest.mark.unit

_OCDID = "ocd-jurisdiction/country:us/state:vt/place:stowe/government"
_NEWEST = datetime(2026, 10, 19, tzinfo=timezone.utc)


def _version(version_id: str, first_seen_at: datetime) -> LawVersion:
    return LawVersion(
        id=version_id, law_id=f"law-{version_id}", kind=LawKind.CHARTER, source_url=f"https://example.gov/{version_id}",
        text_blob_id=f"blob-{version_id}", file_blob_id=None, first_seen_at=first_seen_at, last_checked_at=first_seen_at,
        pipeline_run_id="law-run", uploaded_by_user_id=None, form_of_government=None,
    )


# The newest is not the first: what is written is the newest of all of them.
_LAW = [_version("charter", datetime(2026, 9, 1, tzinfo=timezone.utc)), _version("code", _NEWEST)]
_MEMBER = GoverningLawPost(
    role="member", label="Selectboard member", organization_id="Select Board", maximum_memberships=5,
    sources=[Source(url="https://example.gov/charter", note="five members elected at large", extras=SourceExtras(law_version_id="charter", matched_in=QuoteScope.SENTENCE))],
)


def _context(law_versions: list[LawVersion], outcomes: RoleOutcomes | None) -> OrganizationsCollectorContext:
    return OrganizationsCollectorContext(
        pipeline_run_id="run-1",
        current_state=OrganizationsCollectorStep.WRITE,
        data=OrganizationsCollectorData(
            jurisdiction_ocdid=_OCDID,
            config=OrganizationsCollectorConfig(
                name="Stowe town", law_versions=law_versions,
                jurisdiction_config=merged_config(ConfigFile(), ConfigFile()), government_form=None,
            ),
            outcomes=outcomes,
        ),
    )


async def _write(context: OrganizationsCollectorContext):
    patch_extras = AsyncMock()
    with patch("runners.pipeline02_organizations_collector.transitions.main.civicpatch_api.patch_jurisdiction_extras", new=patch_extras):
        written, state = await write(MagicMock(), MagicMock(), context, MagicMock())
    return written, state, patch_extras


@pytest.mark.asyncio
async def test_the_posts_are_written_with_the_newest_law_version_they_were_read_from():
    written, state, patch_extras = await _write(_context(_LAW, RoleOutcomes(posts=[_MEMBER])))

    assert state == PipelineRunStatus.SUCCESS
    [call] = patch_extras.await_args_list
    _client, ocdid, extras = call.args
    assert ocdid == _OCDID
    assert extras.extras_organizations.posts == [_MEMBER]
    assert extras.extras_organizations.extras.newest_law_version_seen_at == _NEWEST
    assert written.data.organizations == extras.extras_organizations


@pytest.mark.asyncio
async def test_the_posts_are_written_with_the_hash_of_what_was_read():
    context = _context(_LAW, RoleOutcomes(posts=[_MEMBER]))
    hashed = context.model_copy(update={"data": context.data.model_copy(update={"input_hash": "7c21"})})

    _, _, patch_extras = await _write(hashed)

    [call] = patch_extras.await_args_list
    assert call.args[2].extras_organizations.extras.input_hash == "7c21"


@pytest.mark.asyncio
async def test_a_law_that_establishes_nothing_is_written_as_no_posts():
    _, _, patch_extras = await _write(_context(_LAW, RoleOutcomes()))

    [call] = patch_extras.await_args_list
    assert call.args[2].extras_organizations.posts == []


@pytest.mark.asyncio
async def test_no_law_read_writes_nothing():
    _, state, patch_extras = await _write(_context([], None))

    assert state == PipelineRunStatus.SUCCESS
    patch_extras.assert_not_awaited()
