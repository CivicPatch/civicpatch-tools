"""What the issues page reads: the two listings, their counts, and one issue by id.

`issues.py` owns the other half — filing, settling, and whether an issue blocks a scrape.
"""

from typing import Any

import shared.utils.id_utils
from database.database import get_pool
from psycopg import sql
from psycopg.rows import dict_row
from schemas.issues import ChangesetIssueRow, RunIssueRow
from schemas.jurisdiction_pipelines import CellKey
from shared.utils.issue_types import IssueType
from shared.utils.statuses import PipelineIssueStatus, PipelineRunKind


def _jurisdiction_entry(ocdid: str | None, name: str | None) -> list[dict]:
    """A list of one: an issue has exactly one subject, so one jurisdiction."""
    if not ocdid:
        return []
    try:
        state = shared.utils.id_utils.parse_jurisdiction_ocdid(ocdid).state
    except ValueError:
        return []
    return [{"jurisdiction_ocdid": ocdid, "name": name or ocdid, "state": state}]


_RUN_JURISDICTION = sql.SQL("run.jurisdiction_ocdid")
_CHANGESET_JURISDICTION = sql.SQL("changesets.jurisdiction_ocdid")


def _with_pipeline(
    where: sql.Composable, params: list[Any], pipeline_kind: PipelineRunKind | None
) -> tuple[sql.Composable, list[Any]]:
    """Narrows a run listing to one pipeline's runs; it joins `pipeline_runs` as `run`."""
    if pipeline_kind is None:
        return where, params
    return where + sql.SQL(" AND run.kind = %s"), [*params, pipeline_kind]


def _with_cells(
    where: sql.Composable, params: list[Any], cells: list[CellKey] | None
) -> tuple[sql.Composable, list[Any]]:
    """Narrows a run listing to these (jurisdiction, pipeline) cells; None leaves it whole."""
    if cells is None:
        return where, params
    ocdids = [cell.jurisdiction_ocdid for cell in cells]
    kinds = [cell.kind.value for cell in cells]
    clause = sql.SQL(" AND (run.jurisdiction_ocdid, run.kind) IN (SELECT * FROM unnest(%s::text[], %s::text[]))")
    return where + clause, [*params, ocdids, kinds]


def _listing_filters(
    issue_types: list[str],
    state_code: str | None,
    show_archived: bool,
    jurisdiction_column: sql.Composable,
    jurisdiction_ocdid: str | None,
) -> tuple[sql.Composable, list[Any]]:
    """The caller names its jurisdiction column: bare, it is ambiguous against the
    `jurisdictions` join the listings carry."""
    statuses = (
        [PipelineIssueStatus.RESOLVED, PipelineIssueStatus.SUPERSEDED]
        if show_archived
        else [PipelineIssueStatus.PENDING]
    )
    conditions: list[sql.Composable] = [
        sql.SQL("issue.status IN ({})").format(
            sql.SQL(", ").join(sql.Placeholder() for _ in statuses)
        )
    ]
    params: list[Any] = list(statuses)
    if issue_types:
        conditions.append(
            sql.SQL("issue.issue_type IN ({})").format(
                sql.SQL(", ").join(sql.Placeholder() for _ in issue_types)
            )
        )
        params.extend(issue_types)
    if state_code:
        conditions.append(sql.SQL("{} LIKE %s").format(jurisdiction_column))
        params.append(f"%state:{state_code.lower()}%")
    if jurisdiction_ocdid:
        conditions.append(sql.SQL("{} = %s").format(jurisdiction_column))
        params.append(jurisdiction_ocdid)
    return sql.SQL("WHERE ") + sql.SQL(" AND ").join(conditions), params


def _row(record: dict[str, Any], jurisdiction_name: str | None) -> dict:
    jurisdictions = _jurisdiction_entry(record["jurisdiction_ocdid"], jurisdiction_name)
    return {
        "id": record["id"],
        "issue": {"issue_type": record["issue_type"], "data": record["data"]},
        "status": record["status"],
        "resolved_at": record["resolved_at"].isoformat() if record["resolved_at"] else None,
        "created_at": record["created_at"].isoformat() if record["created_at"] else None,
        "is_flagged": record["is_flagged"],
        "changeset_id": record["changeset_id"],
        "states": sorted({j["state"] for j in jurisdictions if j["state"]}),
        "jurisdictions": jurisdictions,
    }


def _run_row(record: dict[str, Any], jurisdiction_name: str | None) -> RunIssueRow:
    return RunIssueRow.model_validate(
        {
            **_row(record, jurisdiction_name),
            "pipeline_run_id": record["pipeline_run_id"],
            "pipeline_kind": record["pipeline_kind"],
        }
    )


_ISSUE_COLUMNS = """
    issue.id::text AS id, issue.issue_type, issue.data, issue.status,
    issue.resolved_at, issue.created_at, issue.is_flagged
"""
_RUN_COLUMNS = """
    run.jurisdiction_ocdid, run.changeset_id::text AS changeset_id,
    issue.pipeline_run_id::text AS pipeline_run_id, run.kind AS pipeline_kind
"""
_CHANGESET_COLUMNS = """
    changesets.jurisdiction_ocdid, changesets.id::text AS changeset_id
"""


async def get_pipeline_run_issues_page(
    issue_types: list[str],
    page: int,
    per_page: int,
    sort_desc: bool = True,
    state_code: str | None = None,
    show_archived: bool = False,
    pipeline_kind: PipelineRunKind | None = None,
    cells: list[CellKey] | None = None,
    jurisdiction_ocdid: str | None = None,
) -> tuple[list[RunIssueRow], int]:
    """What the scrapes reported. Keyed on the run's own jurisdiction, so a run that died
    before ingest still appears."""
    filters = _listing_filters(issue_types, state_code, show_archived, _RUN_JURISDICTION, jurisdiction_ocdid)
    where, params = _with_cells(*_with_pipeline(*filters, pipeline_kind), cells)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            sql.SQL("""
            SELECT {columns}, {run_columns},
                   COALESCE(j.data->>'name', run.jurisdiction_ocdid) AS jurisdiction_name,
                   COUNT(*) OVER() AS total_count
            FROM pipeline_run_issues issue
            JOIN pipeline_runs run ON run.id = issue.pipeline_run_id
            LEFT JOIN jurisdictions j ON j.jurisdiction_ocdid = run.jurisdiction_ocdid
            {where}
            -- id tiebreaks created_at ties so paging is stable and ASC is a true reverse of DESC.
            ORDER BY issue.created_at {order}, issue.id {order}
            LIMIT %s OFFSET %s
            """).format(
                columns=sql.SQL(_ISSUE_COLUMNS),
                run_columns=sql.SQL(_RUN_COLUMNS),
                where=where,
                order=sql.SQL("DESC") if sort_desc else sql.SQL("ASC"),
            ),
            params + [per_page, (page - 1) * per_page],
        )
        rows = await cur.fetchall()
    total = rows[0]["total_count"] if rows else 0
    return [_run_row(row, row["jurisdiction_name"]) for row in rows], total


async def get_changeset_issues_page(
    issue_types: list[str],
    page: int,
    per_page: int,
    sort_desc: bool = True,
    state_code: str | None = None,
    show_archived: bool = False,
    jurisdiction_ocdid: str | None = None,
) -> tuple[list[ChangesetIssueRow], int]:
    """What people reported while reviewing."""
    where, params = _listing_filters(
        issue_types, state_code, show_archived, _CHANGESET_JURISDICTION, jurisdiction_ocdid
    )
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            sql.SQL("""
            SELECT {columns}, {changeset_columns},
                   COALESCE(j.data->>'name', changesets.jurisdiction_ocdid) AS jurisdiction_name,
                   COUNT(*) OVER() AS total_count
            FROM changeset_issues issue
            JOIN changesets ON changesets.id = issue.changeset_id
            LEFT JOIN jurisdictions j
                   ON j.jurisdiction_ocdid = changesets.jurisdiction_ocdid
            {where}
            -- id tiebreaks created_at ties so paging is stable and ASC is a true reverse of DESC.
            ORDER BY issue.created_at {order}, issue.id {order}
            LIMIT %s OFFSET %s
            """).format(
                columns=sql.SQL(_ISSUE_COLUMNS),
                changeset_columns=sql.SQL(_CHANGESET_COLUMNS),
                where=where,
                order=sql.SQL("DESC") if sort_desc else sql.SQL("ASC"),
            ),
            params + [per_page, (page - 1) * per_page],
        )
        rows = await cur.fetchall()
    total = rows[0]["total_count"] if rows else 0
    return [ChangesetIssueRow.model_validate(_row(row, row["jurisdiction_name"])) for row in rows], total


async def get_pipeline_run_issue_counts(
    state_code: str | None = None,
    pipeline_kind: PipelineRunKind | None = None,
    cells: list[CellKey] | None = None,
    jurisdiction_ocdid: str | None = None,
) -> dict[str, int]:
    filters = _listing_filters([], state_code, False, _RUN_JURISDICTION, jurisdiction_ocdid)
    where, params = _with_cells(*_with_pipeline(*filters, pipeline_kind), cells)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            sql.SQL("""
            SELECT issue.issue_type, COUNT(*)::int AS issue_count
            FROM pipeline_run_issues issue
            JOIN pipeline_runs run ON run.id = issue.pipeline_run_id
            {where}
            GROUP BY issue.issue_type
            """).format(where=where),
            params,
        )
        return {row["issue_type"]: row["issue_count"] for row in await cur.fetchall()}


async def get_changeset_issue_counts(
    state_code: str | None = None, jurisdiction_ocdid: str | None = None
) -> dict[str, int]:
    where, params = _listing_filters([], state_code, False, _CHANGESET_JURISDICTION, jurisdiction_ocdid)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            sql.SQL("""
            SELECT issue.issue_type, COUNT(*)::int AS issue_count
            FROM changeset_issues issue
            JOIN changesets ON changesets.id = issue.changeset_id
            {where}
            GROUP BY issue.issue_type
            """).format(where=where),
            params,
        )
        return {row["issue_type"]: row["issue_count"] for row in await cur.fetchall()}


async def get_issue_by_id(issue_id: str) -> RunIssueRow | ChangesetIssueRow | None:
    """Probes both: a caller holding an id does not know which page it came from."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            sql.SQL("""
            SELECT {columns}, {run_columns}
            FROM pipeline_run_issues issue
            JOIN pipeline_runs run ON run.id = issue.pipeline_run_id
            WHERE issue.id = %s
            """).format(columns=sql.SQL(_ISSUE_COLUMNS), run_columns=sql.SQL(_RUN_COLUMNS)),
            (issue_id,),
        )
        row = await cur.fetchone()
        if row:
            return _run_row(row, None)

        await cur.execute(
            sql.SQL("""
            SELECT {columns}, {changeset_columns}
            FROM changeset_issues issue
            JOIN changesets ON changesets.id = issue.changeset_id
            WHERE issue.id = %s
            """).format(columns=sql.SQL(_ISSUE_COLUMNS), changeset_columns=sql.SQL(_CHANGESET_COLUMNS)),
            (issue_id,),
        )
        row = await cur.fetchone()
    if row is None:
        return None
    return ChangesetIssueRow.model_validate(_row(row, None))


# Keyed on the run, so the state comes straight off it rather than through the changeset — which
# a capped run may not even have. Windowed to the calendar month because that is the window the
# cap it refers to is measured over: "hit twice" means twice this month, not twice ever.
COST_CAP_HITS_SQL = """
SELECT count(*)::int
FROM pipeline_run_issues issue
JOIN pipeline_runs run ON run.id = issue.pipeline_run_id
JOIN jurisdictions j ON j.jurisdiction_ocdid = run.jurisdiction_ocdid
WHERE issue.issue_type = %(issue_type)s
  AND j.state = %(state)s
  AND run.kind = %(kind)s
  AND issue.created_at >= date_trunc('month', now() AT TIME ZONE 'utc')
"""

async def count_cost_cap_hits_this_month(state: str, kind: PipelineRunKind) -> int:
    """One truncated run is noise; a third of them means the cap is below what the state
    costs."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            COST_CAP_HITS_SQL,
            {"issue_type": IssueType.COST_CAP_REACHED, "state": state, "kind": kind},
        )
        row = await cur.fetchone()
    assert row, "count(*) always returns a row"
    return row[0]
