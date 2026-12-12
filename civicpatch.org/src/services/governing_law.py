"""What a governing_law_collector run is told when it starts."""

import database.governing_law as governing_law_db
import database.documents as documents_db
import database.laws as laws_db
from core.documents import with_documents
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
    laws = await laws_read_by(jurisdiction_ocdid)
    found = await documents_db.get_law_documents([law.id for law in laws])
    return CollectorConfig(name=name, laws=with_documents(laws, found))


async def laws_read_by(jurisdiction_ocdid: str) -> list[SavedLaw]:
    """The laws a place's pipeline 1 run reads: its own, then its state's."""
    laws = await laws_db.get_laws(jurisdiction_ocdid)
    parsed = parse_jurisdiction_ocdid(jurisdiction_ocdid)
    if parsed.level == JurisdictionLevel.STATE:
        return laws
    return [*laws, *await laws_db.get_laws(state_jurisdiction_ocdid(parsed.state))]
