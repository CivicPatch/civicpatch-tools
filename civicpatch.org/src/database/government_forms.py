import database.jurisdiction_configs as jurisdiction_configs_db
from core.organization_build import GovernmentFormInputs, law_organization_names
from core.organization_derivation import NOTHING_RESOLVED, ResolvedGovernment, resolve_government
from database.database import get_pool
from pydantic import TypeAdapter
from shared.schemas import GoverningLawOrganizations, GovernmentForm, GovernmentFormSource, JurisdictionLevel, RunFormSource
from shared.utils.id_utils import parse_jurisdiction_ocdid
from shared.utils.layered_config import jurisdiction_config

# cp.org's own column, set by a person or a run; the open-data sync never writes it.
_INPUTS_SELECT = (
    "SELECT jurisdiction_ocdid, data->>'name', extras_government_form, extras_organizations FROM jurisdictions"
)


def _inputs(row) -> GovernmentFormInputs:
    answer = GoverningLawOrganizations.model_validate(row[3]) if row[3] is not None else None
    return GovernmentFormInputs(
        jurisdiction_ocdid=row[0],
        name=row[1] or "",
        government_form=row[2],
        law_organization_names=law_organization_names(answer),
    )


async def get_government_form_inputs(jurisdiction_ocdid: str) -> GovernmentFormInputs | None:
    """None for an unknown or inactive jurisdiction."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            _INPUTS_SELECT + " WHERE jurisdiction_ocdid = %s AND status = 'active'",
            (jurisdiction_ocdid,),
        )
        row = await cur.fetchone()
    return _inputs(row) if row else None


async def get_resolved_government(jurisdiction_ocdid: str) -> ResolvedGovernment:
    """The jurisdiction's government form as of now (the saved one, else what the config decides) and
    its candidates. Nothing for a state, or an unknown or inactive jurisdiction."""
    jurisdiction = await get_government_form_inputs(jurisdiction_ocdid)
    layer = config_layer(jurisdiction) if jurisdiction else None
    if jurisdiction is None or layer is None:
        return NOTHING_RESOLVED
    config = jurisdiction_config(await jurisdiction_configs_db.get_jurisdiction_configs(), *layer)
    return resolve_government(config, jurisdiction.name, jurisdiction.government_form)


def config_layer(jurisdiction: GovernmentFormInputs) -> tuple[str, JurisdictionLevel] | None:
    """The (state, level) whose config files apply; None for a state, which has no government form."""
    parsed = parse_jurisdiction_ocdid(jurisdiction.jurisdiction_ocdid)
    if parsed.level == JurisdictionLevel.STATE:
        return None
    return parsed.state, parsed.level


async def list_government_form_inputs(cur, state: str, level: str) -> list[GovernmentFormInputs]:
    """Every active jurisdiction of one state and level: what a merged config file governs."""
    await cur.execute(
        _INPUTS_SELECT + " WHERE state = %s AND level = %s AND status = 'active' ORDER BY jurisdiction_ocdid",
        (state, level),
    )
    return [_inputs(row) for row in await cur.fetchall()]


async def get_government_form_source(jurisdiction_ocdid: str) -> GovernmentFormSource | None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT extras_government_form_source FROM jurisdictions WHERE jurisdiction_ocdid = %s", (jurisdiction_ocdid,)
        )
        row = await cur.fetchone()
    if row is None or row[0] is None:
        return None
    return TypeAdapter(GovernmentFormSource).validate_python(row[0])


async def save_government_form(
    cur, jurisdiction_ocdid: str, government_form: GovernmentForm, source: GovernmentFormSource
) -> bool:
    """False when a run's form would replace a person's: nothing is saved."""
    query = _SAVE_UNLESS_A_PERSONS if isinstance(source, RunFormSource) else _SAVE
    await cur.execute(query, (government_form, source.model_dump_json(), jurisdiction_ocdid))
    return cur.rowcount == 1


_SAVE = (
    "UPDATE jurisdictions SET extras_government_form = %s, extras_government_form_source = %s::jsonb "
    "WHERE jurisdiction_ocdid = %s"
)
# A person's source is the one with `PersonFormSource.user_id`.
_SAVE_UNLESS_A_PERSONS = (
    _SAVE + " AND (extras_government_form_source IS NULL OR NOT extras_government_form_source ? 'user_id')"
)
