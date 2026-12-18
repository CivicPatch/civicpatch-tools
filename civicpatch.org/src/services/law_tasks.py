import database.blocked_downloads as blocked_downloads_db
import database.issues as issues_db
import database.jurisdictions as jurisdictions_db
import database.law_versions as law_versions_db
import database.pipeline_runs as pipeline_runs_db
import services.documents as documents_service
import services.laws as laws_service
from core.law_tasks import LawTask, LawTaskFacts, TaskPlace, next_law_task, places_to_collect
from core.required_laws import has_a_statute
from pydantic import BaseModel, ConfigDict
from schemas.laws import LawSave, SavedLaws
from shared.utils.id_utils import state_jurisdiction_ocdid
from shared.utils.statuses import PipelineRunKind


class SavedAndStarted(BaseModel):
    model_config = ConfigDict(frozen=True)

    saved: SavedLaws
    pipeline_run_ids: list[str]


async def get_next_law_task(state: str) -> LawTask:
    return next_law_task(await _facts(state.lower()))


async def save_laws_and_collect(saves: list[LawSave], user_id: str, dispatch_mode: str) -> SavedAndStarted:
    saved = await laws_service.save_laws(saves, user_id)
    pipeline_run_ids: list[str] = []
    for jurisdiction_ocdid in places_to_collect(saves):
        pipeline_run_id = await documents_service.start_law_run(jurisdiction_ocdid, user_id, dispatch_mode)
        if pipeline_run_id is not None:
            pipeline_run_ids.append(pipeline_run_id)
    return SavedAndStarted(saved=saved, pipeline_run_ids=pipeline_run_ids)


async def _facts(state: str) -> LawTaskFacts:
    state_ocdid = state_jurisdiction_ocdid(state)
    name = await jurisdictions_db.get_active_jurisdiction_name(state_ocdid)
    if name is None:
        raise laws_service.UnknownJurisdiction(state_ocdid)
    in_flight = await pipeline_runs_db.jurisdiction_ocdids_with_unfinished_runs_in_state(
        state, PipelineRunKind.GOVERNING_LAW_COLLECTOR
    )
    # Invariant: at most len(in_flight) listed places are in flight, so one more holds a place to work on if any is left.
    place_misses, places_with_misses = await documents_service.get_blocked_downloads(
        state, blocked_downloads_db.LAW_MISSES, len(in_flight) + 1, 0
    )
    return LawTaskFacts(
        state=TaskPlace(jurisdiction_ocdid=state_ocdid, name=name),
        statute_stored=has_a_statute(await law_versions_db.get_newest_law_versions(state_ocdid)),
        statute_miss=await blocked_downloads_db.get_pending_law_issue(state_ocdid),
        quote_miss=await issues_db.get_pending_quote_miss(state_ocdid),
        place_misses=place_misses,
        places_with_misses=places_with_misses,
        in_flight=frozenset(in_flight),
    )
