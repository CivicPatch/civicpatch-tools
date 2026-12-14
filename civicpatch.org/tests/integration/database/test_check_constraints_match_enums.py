"""Every `CHECK (col = ANY (ARRAY[...]))` against the enum it copies.

Eleven constraints in this schema restate a Python enum in SQL. The enum is the readable
definition; the constraint is enforcement Postgres is uniquely able to do — it catches a stray
UPDATE from psql that no Python guard will ever see. What was missing is anything binding the
two, so a migration could drop a value from one and leave the other behind.

Migration 174 is the case in point: `PR_OPENED` left `PipelineIssueStatus` and the constraint
had to be remembered by hand. This is what remembers.

Real DB because the thing under test is the constraint definition; nothing in Python can
evaluate it.
"""

import re

import pytest

from database.changeset_batches import BatchKind, BatchStatus
from database.database import get_pool
from database.review_sessions import ReviewSessionEntryStatus
from schemas.claims import ClaimKind, EntityType
from schemas.common import ApiKeyScope, UserRole
from schemas.documents import DocumentKind, DocumentTag, ObtainedHow
from schemas.jurisdiction_pipelines import PipelineOutcome
from schemas.roster_comparisons import PersonOutcome
from shared.schemas import GovernmentForm, JurisdictionLevel, RoleAliasStatus, RoleStatus, SelectionMethod
from shared.utils.statuses import (
    ChangesetKind,
    DismissalReason,
    OrganizationPlacedBy,
    PipelineIssueStatus,
    PipelineRunKind,
)

# Constraint name → the enum it copies, every member of it.
EXACT = {
    "changesets_kind_check": ChangesetKind,
    "changesets_dismissed_reason_valid": DismissalReason,
    # Two tables since migration 186, each with its own copy of the same vocabulary.
    "pipeline_run_issues_status_check": PipelineIssueStatus,
    "changeset_issues_status_check": PipelineIssueStatus,
    "claims_kind_check": ClaimKind,
    "claims_entity_type_check": EntityType,
    "changeset_batches_kind_check": BatchKind,
    "changeset_batches_status_check": BatchStatus,
    "roles_status_check": RoleStatus,
    "roles_selection_method_check": SelectionMethod,
    "role_aliases_status_check": RoleAliasStatus,
    "users_role_valid": UserRole,
    "review_session_entries_status_check": ReviewSessionEntryStatus,
    "jurisdictions_extras_government_form_check": GovernmentForm,
    "pipeline_runs_kind_check": PipelineRunKind,
    "pipeline_settings_kind_check": PipelineRunKind,
    "roster_comparison_people_outcome_check": PersonOutcome,
    "roster_comparison_runs_level_check": JurisdictionLevel,
    "roster_comparison_drafts_level_check": JurisdictionLevel,
    "api_keys_scope_check": ApiKeyScope,
    "source_records_organization_placed_by_check": OrganizationPlacedBy,
    "pipeline_outcomes_outcome_check": PipelineOutcome,
    "jurisdiction_documents_kind_check": DocumentKind,
    "jurisdiction_documents_obtained_how_check": ObtainedHow,
    "document_tags_tag_check": DocumentTag,
}

# No enum behind it: `active`/`inactive` exists only here and in the SQL that reads it.
# Listed so its absence is a recorded choice rather than an oversight.
NO_ENUM = {"jurisdictions_status_check"}

_QUOTED = re.compile(r"'([^']*)'::text")


async def _constraint_values() -> dict[str, set[str]]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            SELECT conname, pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE contype = 'c' AND pg_get_constraintdef(oid) LIKE '%ANY (ARRAY%'
            """
        )
        return {name: set(_QUOTED.findall(definition)) for name, definition in await cur.fetchall()}


@pytest.mark.asyncio
@pytest.mark.integration
async def test_each_constraint_holds_exactly_its_enum():
    found = await _constraint_values()
    mismatched = {
        name: (found.get(name), {member.value for member in enum})
        for name, enum in EXACT.items()
        if found.get(name) != {member.value for member in enum}
    }
    assert not mismatched, f"constraint and enum disagree: {mismatched}"


@pytest.mark.asyncio
@pytest.mark.integration
async def test_every_vocabulary_constraint_is_accounted_for():
    """A new one must be mapped to its enum or explicitly recorded as having none — otherwise
    it is the twelfth hand-maintained copy and nothing is watching it."""
    found = await _constraint_values()
    assert set(found) == set(EXACT) | NO_ENUM
