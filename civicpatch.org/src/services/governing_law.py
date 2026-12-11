"""What a governing_law_collector run is told when it starts."""

import database.governing_law as governing_law_db
import database.law_uploads as law_uploads_db
import database.laws as laws_db
from core.law_uploads import with_uploads
from pydantic import BaseModel
from shared.schemas import CollectedLaw, JurisdictionLevel, SavedLaw
from shared.utils.id_utils import parse_jurisdiction_ocdid, state_jurisdiction_ocdid


class UnknownJurisdiction(Exception):
    pass


class CollectorConfig(BaseModel):
    """What `/pipeline_runs/{id}/collector_config` answers for a governing_law_collector run."""

    name: str
    # Its own laws, then its state's (a state's are its own): what pipeline 1 collects, by id to store under.
    laws: list[CollectedLaw]


async def collector_config(jurisdiction_ocdid: str) -> CollectorConfig:
    name = await governing_law_db.get_jurisdiction_name(jurisdiction_ocdid)
    if name is None:
        raise UnknownJurisdiction(jurisdiction_ocdid)
    laws = await _laws(jurisdiction_ocdid)
    uploads = await law_uploads_db.get_current_law_uploads([law.id for law in laws])
    return CollectorConfig(name=name, laws=with_uploads(laws, uploads))


async def _laws(jurisdiction_ocdid: str) -> list[SavedLaw]:
    laws = await laws_db.get_laws(jurisdiction_ocdid)
    parsed = parse_jurisdiction_ocdid(jurisdiction_ocdid)
    if parsed.level == JurisdictionLevel.STATE:
        return laws
    return [*laws, *await laws_db.get_laws(state_jurisdiction_ocdid(parsed.state))]
