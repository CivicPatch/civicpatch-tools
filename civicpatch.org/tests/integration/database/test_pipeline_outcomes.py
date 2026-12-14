"""Each jurisdiction's outcome per pipeline, against real Postgres.

The point is the one SQL rule every list and count reads: the finished run started last, a cancelled one
skipped; ERROR fails; a pending issue the pipeline filed warns. Isolation: sentinel state 'zo'.
"""

import pytest
import pytest_asyncio

from database.database import get_pool
from database.issues import upsert_issue
from database.pipeline_outcome_refresh import refresh_pipeline_outcomes
from database.pipeline_outcomes import (
    count_never_run,
    count_outcomes_by_kind,
    count_running_by_step,
    get_outcome_facts,
    get_matching_cells,
    get_outcome_page,
    get_pending_issue_facts,
)
from schemas.jurisdiction_pipelines import CellKey, OutcomeFilter, PipelineOutcome
from shared.utils.issue_types import IssueType
from shared.utils.pipeline_steps import PeopleCollectorStep
from shared.utils.statuses import PipelineIssueStatus, PipelineRunKind, PipelineRunStatus
from tests.integration import factories

_STATE = "zo"
LAW = PipelineRunKind.GOVERNING_LAW_COLLECTOR
ORGANIZATIONS = PipelineRunKind.ORGANIZATIONS_COLLECTOR
PEOPLE = PipelineRunKind.PEOPLE_COLLECTOR


def _ocdid(slug: str) -> str:
    return f"ocd-jurisdiction/country:us/state:zo/place:{slug}/government"


ALDER = _ocdid("alder")
BIRCH = _ocdid("birch")
CEDAR = _ocdid("cedar")
DOGWOOD = _ocdid("dogwood")
_ALL = (ALDER, BIRCH, CEDAR, DOGWOOD)


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        for ocdid in _ALL:
            await cur.execute(
                "DELETE FROM pipeline_run_issues WHERE pipeline_run_id IN ("
                "  SELECT id FROM pipeline_runs WHERE jurisdiction_ocdid = %s)",
                (ocdid,),
            )
            await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = %s", (ocdid,))
            await cur.execute("DELETE FROM pipeline_outcomes WHERE jurisdiction_ocdid = %s", (ocdid,))
            await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = %s", (ocdid,))
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    for ocdid, name in ((ALDER, "Alder"), (BIRCH, "Birch"), (CEDAR, "Cedar"), (DOGWOOD, "Dogwood")):
        await factories.seed_jurisdiction(ocdid, _STATE, name=name)
    yield
    await _wipe()


async def _finished(
    ocdid: str, kind: PipelineRunKind, status: PipelineRunStatus, days_ago: int = 0, *, started_days_ago: int | None = None
) -> str:
    """A finished run, its start and end set outright so the order between runs never rides on clock ticks."""
    run_id = await factories.start_run(ocdid, kind=kind)
    started = days_ago if started_days_ago is None else started_days_ago
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "UPDATE pipeline_runs SET status = %s, created_at = now() - make_interval(days => %s),"
            " finished_at = now() - make_interval(days => %s) WHERE id = %s",
            (status, started, days_ago, run_id),
        )
        await refresh_pipeline_outcomes(cur, [run_id])
        await conn.commit()
    return run_id


def _picked(
    outcomes=(PipelineOutcome.FAILED, PipelineOutcome.WARNING, PipelineOutcome.NOT_RUN, PipelineOutcome.OK),
    *,
    running=False,
    pipeline=None,
    issue_types=(),
    step=None,
    name_query=None,
    jurisdiction_ocdid=None,
) -> OutcomeFilter:
    return OutcomeFilter(
        state_code=_STATE,
        name_query=name_query,
        jurisdiction_ocdid=jurisdiction_ocdid,
        outcomes=frozenset(outcomes),
        running=running,
        pipeline=pipeline,
        issue_types=frozenset(issue_types),
        step=step,
    )


async def _resolve_issues_of(run_id: str) -> None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "UPDATE pipeline_run_issues SET status = %s, resolved_at = now() WHERE pipeline_run_id = %s",
            (PipelineIssueStatus.RESOLVED, run_id),
        )
        await refresh_pipeline_outcomes(cur, [run_id])
        await conn.commit()


async def _outcome(ocdid: str, kind: PipelineRunKind) -> PipelineOutcome:
    facts = await get_outcome_facts([ocdid])
    return next(fact.outcome for fact in facts if fact.kind == kind)


async def _listed(outcome_filter: OutcomeFilter) -> list[str]:
    jurisdictions, _ = await get_outcome_page(outcome_filter, 1, 25)
    return [j.jurisdiction_ocdid for j in jurisdictions]


# The rule, row by row


@pytest.mark.integration
@pytest.mark.asyncio
async def test_no_finished_run_is_not_run():
    await factories.start_run(ALDER, kind=LAW)
    assert await _outcome(ALDER, LAW) == PipelineOutcome.NOT_RUN


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_errored_latest_run_fails():
    await _finished(ALDER, LAW, PipelineRunStatus.SUCCESS, days_ago=3)
    await _finished(ALDER, LAW, PipelineRunStatus.ERROR)
    assert await _outcome(ALDER, LAW) == PipelineOutcome.FAILED


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_success_with_a_pending_issue_warns():
    run_id = await _finished(ALDER, ORGANIZATIONS, PipelineRunStatus.SUCCESS)
    await upsert_issue(run_id, factories.cost_cap_issue())
    assert await _outcome(ALDER, ORGANIZATIONS) == PipelineOutcome.WARNING


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_error_fails_even_with_a_pending_issue():
    run_id = await _finished(ALDER, LAW, PipelineRunStatus.ERROR)
    await upsert_issue(run_id, factories.pipeline_error_issue())
    assert await _outcome(ALDER, LAW) == PipelineOutcome.FAILED


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_resolved_run_with_a_pending_issue_warns():
    run_id = await _finished(ALDER, PEOPLE, PipelineRunStatus.RESOLVED)
    await upsert_issue(run_id, factories.no_roster_found_issue())
    assert await _outcome(ALDER, PEOPLE) == PipelineOutcome.WARNING


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_resolved_issue_on_the_latest_run_does_not_warn():
    run_id = await _finished(ALDER, ORGANIZATIONS, PipelineRunStatus.SUCCESS)
    await upsert_issue(run_id, factories.cost_cap_issue())
    await _resolve_issues_of(run_id)
    assert await _outcome(ALDER, ORGANIZATIONS) == PipelineOutcome.OK


@pytest.mark.integration
@pytest.mark.asyncio
async def test_only_cancelled_runs_is_not_run():
    await _finished(ALDER, LAW, PipelineRunStatus.CANCELLED, days_ago=1)
    await _finished(ALDER, LAW, PipelineRunStatus.CANCELLED)
    assert await _outcome(ALDER, LAW) == PipelineOutcome.NOT_RUN


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_clean_success_is_ok_and_resolved_counts_as_success():
    await _finished(ALDER, LAW, PipelineRunStatus.SUCCESS)
    await _finished(ALDER, PEOPLE, PipelineRunStatus.RESOLVED)
    assert (await _outcome(ALDER, LAW), await _outcome(ALDER, PEOPLE)) == (PipelineOutcome.OK, PipelineOutcome.OK)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_cancelled_latest_run_is_skipped_for_the_one_before():
    await _finished(ALDER, LAW, PipelineRunStatus.ERROR, days_ago=2)
    await _finished(ALDER, LAW, PipelineRunStatus.CANCELLED)
    assert await _outcome(ALDER, LAW) == PipelineOutcome.FAILED


@pytest.mark.integration
@pytest.mark.asyncio
async def test_of_overlapping_runs_the_one_started_last_counts():
    await _finished(ALDER, LAW, PipelineRunStatus.ERROR, days_ago=0, started_days_ago=3)
    await _finished(ALDER, LAW, PipelineRunStatus.SUCCESS, days_ago=1, started_days_ago=2)
    assert await _outcome(ALDER, LAW) == PipelineOutcome.OK


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_earlier_runs_pending_issue_does_not_warn():
    earlier = await _finished(ALDER, LAW, PipelineRunStatus.SUCCESS, days_ago=5)
    await upsert_issue(earlier, factories.source_blocked_issue())
    await _finished(ALDER, LAW, PipelineRunStatus.SUCCESS)
    assert await _outcome(ALDER, LAW) == PipelineOutcome.OK
    assert [issue.pipeline_run_id for issue in await get_pending_issue_facts([ALDER])] == [earlier]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_facts_name_the_latest_run():
    await _finished(ALDER, LAW, PipelineRunStatus.SUCCESS, days_ago=4)
    latest = await _finished(ALDER, LAW, PipelineRunStatus.ERROR)
    fact = next(f for f in await get_outcome_facts([ALDER]) if f.kind == LAW)
    assert (fact.latest_run_id, fact.latest_status) == (latest, PipelineRunStatus.ERROR)


# The list


async def _seed_spread():
    """Alder fails the law, Birch warns on organizations, Cedar is ok, Dogwood never ran."""
    await _finished(ALDER, LAW, PipelineRunStatus.ERROR)
    birch = await _finished(BIRCH, ORGANIZATIONS, PipelineRunStatus.SUCCESS)
    await upsert_issue(birch, factories.cost_cap_issue())
    for kind in (LAW, ORGANIZATIONS, PEOPLE):
        await _finished(CEDAR, kind, PipelineRunStatus.SUCCESS)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_worst_first_and_never_run_last():
    await _seed_spread()
    assert await _listed(_picked()) == [ALDER, BIRCH, CEDAR, DOGWOOD]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_outcome_pick_keeps_jurisdictions_with_any_pipeline_at_it():
    await _seed_spread()
    assert await _listed(_picked([PipelineOutcome.FAILED, PipelineOutcome.WARNING])) == [ALDER, BIRCH]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_no_outcome_pick_keeps_every_outcome():
    await _seed_spread()
    assert await _listed(_picked([])) == [ALDER, BIRCH, CEDAR, DOGWOOD]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_matching_cells_name_each_pipeline_at_a_picked_outcome():
    await _seed_spread()
    cells = await get_matching_cells(_picked([PipelineOutcome.FAILED, PipelineOutcome.WARNING]))
    assert set(cells) == {
        CellKey(jurisdiction_ocdid=ALDER, kind=LAW),
        CellKey(jurisdiction_ocdid=BIRCH, kind=ORGANIZATIONS),
    }


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_pipeline_pick_reads_only_that_pipeline():
    await _seed_spread()
    assert await _listed(_picked([PipelineOutcome.FAILED, PipelineOutcome.WARNING], pipeline=ORGANIZATIONS)) == [BIRCH]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_issue_pick_keeps_the_latest_runs_that_filed_it():
    await _seed_spread()
    picked = _picked([PipelineOutcome.WARNING], pipeline=ORGANIZATIONS, issue_types=[IssueType.COST_CAP_REACHED])
    assert await _listed(picked) == [BIRCH]
    await upsert_issue(await _finished(BIRCH, LAW, PipelineRunStatus.SUCCESS), factories.pipeline_error_issue())
    assert await _listed(_picked(issue_types=[IssueType.PIPELINE_ERROR])) == [BIRCH]
    assert await _listed(_picked(pipeline=ORGANIZATIONS, issue_types=[IssueType.PIPELINE_ERROR])) == []


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_name_query_narrows_and_counts_match_the_page():
    await _seed_spread()
    jurisdictions, total = await get_outcome_page(_picked(name_query="ced"), 1, 25)
    assert ([j.jurisdiction_ocdid for j in jurisdictions], total) == ([CEDAR], 1)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_jurisdiction_pick_lists_only_that_jurisdiction():
    await _seed_spread()
    jurisdictions, total = await get_outcome_page(_picked(jurisdiction_ocdid=BIRCH), 1, 25)
    assert ([j.jurisdiction_ocdid for j in jurisdictions], total) == ([BIRCH], 1)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_wildcard_typed_in_the_name_query_matches_as_a_separator():
    await _seed_spread()
    assert await _listed(_picked(name_query="c%r")) == []


@pytest.mark.integration
@pytest.mark.asyncio
async def test_running_ignores_outcomes_and_reads_the_step():
    await _seed_spread()
    await factories.start_run(CEDAR, kind=PEOPLE, status=PeopleCollectorStep.CRAWL_PAGE)
    await factories.start_run(BIRCH, kind=PEOPLE, status=PeopleCollectorStep.RESEARCH_MUNICIPALITY)
    assert sorted(await _listed(_picked([], running=True))) == sorted([BIRCH, CEDAR])
    assert sorted(await _listed(_picked([PipelineOutcome.FAILED], running=True))) == sorted([BIRCH, CEDAR])
    on_crawl = _picked([], running=True, pipeline=PEOPLE, step=PeopleCollectorStep.CRAWL_PAGE)
    assert await _listed(on_crawl) == [CEDAR]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_jurisdiction_with_only_a_run_in_flight_is_not_never_run():
    await factories.start_run(DOGWOOD, kind=LAW)
    assert await count_never_run(_STATE) == 3


# The counts


@pytest.mark.integration
@pytest.mark.asyncio
async def test_counts_leave_never_run_jurisdictions_out():
    await _seed_spread()
    law = {count.outcome: count.count for count in (await count_outcomes_by_kind(_STATE))[LAW]}
    assert law == {PipelineOutcome.FAILED: 1, PipelineOutcome.NOT_RUN: 1, PipelineOutcome.OK: 1}
    assert await count_never_run(_STATE) == 1


@pytest.mark.integration
@pytest.mark.asyncio
async def test_runs_in_flight_count_by_step():
    await factories.start_run(ALDER, kind=PEOPLE, status=PeopleCollectorStep.CRAWL_PAGE)
    await factories.start_run(BIRCH, kind=PEOPLE, status=PeopleCollectorStep.CRAWL_PAGE)
    assert (await count_running_by_step(_STATE))[PEOPLE] == {PeopleCollectorStep.CRAWL_PAGE: 2}
