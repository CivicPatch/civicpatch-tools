"""What each issues-page section reads, filtered by state.

Real DB: the listings join `jurisdictions` on top of their anchor table, so the state filter's
column must be qualified — spelled bare it parses and only fails at execution.

Isolation: sentinel state 'zz', cleaned before and after each test. Containment assertions, not
counts: other files seed into 'zz' too.
"""

import pytest
import pytest_asyncio

import database.issue_listings as listings_db
import database.issues as issues_db
from database.database import get_pool
from schemas.issues import IssueJurisdiction, RunIssueRow
from schemas.jurisdiction_pipelines import CellKey
from shared.utils.issue_types import IssueType
from shared.utils.statuses import PipelineRunKind
from tests.integration import factories

_OCDID = "ocd-jurisdiction/country:us/state:zz/place:zz_listings/government"
_OTHER_OCDID = "ocd-jurisdiction/country:us/state:zz/place:zz_listings_other/government"
_STATE = "zz"


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        for ocdid in (_OCDID, _OTHER_OCDID):
            await cur.execute(
                "DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = %s", (ocdid,)
            )
            await cur.execute(
                "DELETE FROM changesets WHERE jurisdiction_ocdid = %s", (ocdid,)
            )
            await cur.execute(
                "DELETE FROM jurisdictions WHERE jurisdiction_ocdid = %s", (ocdid,)
            )
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    await factories.seed_jurisdiction(_OCDID, _STATE, "Zz Listings")
    await factories.seed_jurisdiction(_OTHER_OCDID, _STATE, "Zz Listings Other")
    yield
    await _wipe()


async def _seed_both(ocdid: str = _OCDID) -> tuple[str, str]:
    run_id = await factories.start_run(ocdid)
    changeset_id = await factories.complete_run(run_id)
    await issues_db.upsert_issue(run_id, factories.pipeline_error_issue())
    reported_id = await issues_db.create_user_reported_issue(
        changeset_id, "wrong seat", "not on the council", "", 0, "someone"
    )
    return run_id, reported_id


@pytest.mark.asyncio
@pytest.mark.integration
async def test_a_state_filtered_pipeline_listing_finds_its_run():
    run_id, _ = await _seed_both()

    rows, total = await listings_db.get_pipeline_run_issues_page(
        [], page=1, per_page=50, state_code=_STATE
    )

    assert total >= 1
    mine = [r for r in rows if r.pipeline_run_id == run_id]
    assert len(mine) == 1
    assert mine[0].issue.issue_type == IssueType.PIPELINE_ERROR
    assert mine[0].jurisdictions == [IssueJurisdiction(jurisdiction_ocdid=_OCDID, name="Zz Listings", state=_STATE)]


@pytest.mark.asyncio
@pytest.mark.integration
async def test_a_state_filtered_reported_listing_finds_its_changeset():
    _, reported_id = await _seed_both()

    rows, total = await listings_db.get_changeset_issues_page(
        [], page=1, per_page=50, state_code=_STATE
    )

    assert total >= 1
    mine = [r for r in rows if r.id == reported_id]
    assert len(mine) == 1
    assert mine[0].issue.data.title == "wrong seat"


@pytest.mark.asyncio
@pytest.mark.integration
async def test_another_states_filter_excludes_them():
    """Without this, a filter matching everything would still pass the tests above."""
    run_id, reported_id = await _seed_both()

    run_rows, _ = await listings_db.get_pipeline_run_issues_page(
        [], page=1, per_page=50, state_code="zy"
    )
    reported_rows, _ = await listings_db.get_changeset_issues_page(
        [], page=1, per_page=50, state_code="zy"
    )

    assert not [r for r in run_rows if r.pipeline_run_id == run_id]
    assert not [r for r in reported_rows if r.id == reported_id]


@pytest.mark.asyncio
@pytest.mark.integration
async def test_the_type_filter_keeps_only_that_type():
    """The `IN` clause. Its previous test filtered on `unrecognized_role`, retired by migration
    179, and claimed `isinstance(rows, list)` — so it matched nothing and passed either way."""
    run_id, _ = await _seed_both()
    await issues_db.upsert_issue(run_id, factories.cost_cap_issue())

    rows, _ = await listings_db.get_pipeline_run_issues_page(
        [IssueType.COST_CAP_REACHED], page=1, per_page=50, state_code=_STATE
    )

    mine = [r for r in rows if r.pipeline_run_id == run_id]
    assert [r.issue.issue_type for r in mine] == [IssueType.COST_CAP_REACHED]


@pytest.mark.asyncio
@pytest.mark.integration
async def test_sort_order_reverses():
    """The `ORDER BY` direction branch, which nothing observed before.

    per_page is generous, not 50: the integration DB is left up between runs (see
    tcp-integration in mise.toml) and other state='zz' pending issues can outlive their
    own test's cleanup. Page 1 of DESC and page 1 of ASC are only guaranteed to be exact
    reverses of each other when the page holds every matching row — otherwise they are
    two different windows of a larger set, which looks like a broken ORDER BY but isn't.
    """
    run_id, _ = await _seed_both()
    await issues_db.upsert_issue(run_id, factories.cost_cap_issue())

    newest, _ = await listings_db.get_pipeline_run_issues_page(
        [], page=1, per_page=1000, state_code=_STATE, sort_desc=True
    )
    oldest, _ = await listings_db.get_pipeline_run_issues_page(
        [], page=1, per_page=1000, state_code=_STATE, sort_desc=False
    )

    # Two rows at minimum, or `reversed` of a one-item list would pass trivially.
    assert len(newest) >= 2
    assert [r.id for r in newest] == list(reversed([r.id for r in oldest]))


@pytest.mark.asyncio
@pytest.mark.integration
async def test_the_counts_agree_with_the_listing():
    """The bug's shape: chips reporting rows above a table saying there were none."""
    await _seed_both()

    counts = await listings_db.get_pipeline_run_issue_counts(state_code=_STATE)
    rows, _ = await listings_db.get_pipeline_run_issues_page(
        [], page=1, per_page=200, state_code=_STATE
    )

    assert counts.get(IssueType.PIPELINE_ERROR) == len(
        [r for r in rows if r.issue.issue_type == IssueType.PIPELINE_ERROR]
    )


@pytest.mark.asyncio
@pytest.mark.integration
async def test_a_pipeline_filter_keeps_only_that_pipelines_issues():
    """The issues page narrows to one pipeline through the run each issue hangs off."""
    people_run, _ = await _seed_both()
    law_run = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    await issues_db.upsert_issue(law_run, factories.source_blocked_issue())

    rows, _ = await listings_db.get_pipeline_run_issues_page(
        [], page=1, per_page=200, state_code=_STATE, pipeline_kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR
    )
    counts = await listings_db.get_pipeline_run_issue_counts(
        state_code=_STATE, pipeline_kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR
    )

    run_ids = {r.pipeline_run_id for r in rows}
    assert law_run in run_ids
    assert people_run not in run_ids
    assert counts.get(IssueType.SOURCE_BLOCKED, 0) >= 1


@pytest.mark.asyncio
@pytest.mark.integration
async def test_cells_narrow_the_run_listing_and_its_counts_to_their_pipelines():
    run_id, _ = await _seed_both()
    people = [CellKey(jurisdiction_ocdid=_OCDID, kind=PipelineRunKind.PEOPLE_COLLECTOR)]
    law = [CellKey(jurisdiction_ocdid=_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)]

    async def listed(cells: list[CellKey]) -> list[str]:
        rows, _ = await listings_db.get_pipeline_run_issues_page([], page=1, per_page=50, state_code=_STATE, cells=cells)
        return [r.pipeline_run_id for r in rows]

    assert run_id in await listed(people)
    assert run_id not in await listed(law)
    assert run_id not in await listed([])
    counts = await listings_db.get_pipeline_run_issue_counts(state_code=_STATE, cells=law)
    assert IssueType.PIPELINE_ERROR not in counts


@pytest.mark.asyncio
@pytest.mark.integration
async def test_a_jurisdiction_filter_keeps_only_that_places_issues_and_counts():
    run_id, reported_id = await _seed_both()
    other_run_id, other_reported_id = await _seed_both(_OTHER_OCDID)

    run_rows, run_total = await listings_db.get_pipeline_run_issues_page(
        [], page=1, per_page=50, jurisdiction_ocdid=_OCDID
    )
    reported_rows, reported_total = await listings_db.get_changeset_issues_page(
        [], page=1, per_page=50, jurisdiction_ocdid=_OCDID
    )
    run_counts = await listings_db.get_pipeline_run_issue_counts(jurisdiction_ocdid=_OCDID)
    reported_counts = await listings_db.get_changeset_issue_counts(jurisdiction_ocdid=_OCDID)

    assert ([r.pipeline_run_id for r in run_rows], run_total) == ([run_id], 1)
    assert ([r.id for r in reported_rows], reported_total) == ([reported_id], 1)
    assert run_counts == {IssueType.PIPELINE_ERROR: 1}
    assert reported_counts == {IssueType.USER_REPORTED: 1}
    assert other_run_id not in [r.pipeline_run_id for r in run_rows]
    assert other_reported_id not in [r.id for r in reported_rows]


@pytest.mark.asyncio
@pytest.mark.integration
async def test_a_run_issue_names_its_pipeline_in_the_listing_and_by_id():
    law_run = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    await issues_db.upsert_issue(law_run, factories.source_blocked_issue())

    rows, _ = await listings_db.get_pipeline_run_issues_page([], page=1, per_page=50, jurisdiction_ocdid=_OCDID)
    by_id = await listings_db.get_issue_by_id(rows[0].id)

    assert [r.pipeline_kind for r in rows] == [PipelineRunKind.GOVERNING_LAW_COLLECTOR]
    assert isinstance(by_id, RunIssueRow)
    assert by_id.pipeline_kind == PipelineRunKind.GOVERNING_LAW_COLLECTOR
