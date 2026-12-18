from enum import StrEnum
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field

from core.documents import BlockedDownload
from core.law_reads import PendingLawIssue
from schemas.laws import LawSave
from shared.schemas import JurisdictionLevel
from shared.utils.id_utils import parse_jurisdiction_ocdid
from shared.utils.run_reports import TriedUrl, UnverifiedMark, UnverifiedMarksDetail

GET_NEXT_LAW_TASK = "get_next_law_task"
GET_LAWS = "get_laws"
SAVE_LAWS = "save_laws"
CHECK_LAW_MANIFEST = "check_law_manifest"
START_UPLOADS = "start_uploads"

WAIT_STEPS = (
    "Pipeline 1 is reading these places' laws. Tell the user, wait a few minutes, then call "
    f"{GET_NEXT_LAW_TASK} again.",
)
COLLECT_STATUTE_STEPS = (
    f"{GET_LAWS} for the state. With no statute, save one on the state's ocdid with {SAVE_LAWS}: the link to its "
    "statutes' table of contents.",
    f"Follow {CHECK_LAW_MANIFEST}'s description, step by step, through {START_UPLOADS} and its script.",
    f"Call {GET_NEXT_LAW_TASK} again.",
)
FIX_STATUTE_STEPS = (
    "For each chapter in unverified_marks, open its source_url and find a sentence in its text that sets an office "
    "or how it is chosen: copy it word for word as its form_of_government_quote, or mark the chapter false.",
    "For each url in not_read, get its page again the way its publisher allows a person to, or leave its chapter "
    "out and name it to the user.",
    f"Check the manifest again with {CHECK_LAW_MANIFEST}, show the user what changed and wait for a yes, then zip "
    f"and send it with {START_UPLOADS} and run its script at once.",
    f"Call {GET_NEXT_LAW_TASK} again.",
)
FIND_LAW_STEPS = (
    "A url in blocked or not_read the host refused or challenged: get the file the way its publisher allows a "
    "person to, in the user's own browser or a file they give you, never working around a refusal or a challenge "
    f"page. Show the user the file and wait for a yes, then send it with {START_UPLOADS} and run its script.",
    "A kind in missing_kinds, missing everything with no laws, or a url that is not the law: find the place's own "
    "copy or its publisher's, show the user the link and wait for a yes, then save it with "
    f"{SAVE_LAWS}, which starts the place's run.",
    f"Call {GET_NEXT_LAW_TASK} again.",
)
DONE_STEPS = ("Every law the state and its places need is collected. Tell the user, and stop.",)


class LawTaskKind(StrEnum):
    WAIT = "wait"
    COLLECT_STATUTE = "collect_statute"
    FIX_STATUTE = "fix_statute"
    FIND_LAW = "find_law"
    DONE = "done"


class TaskPlace(BaseModel):
    model_config = ConfigDict(frozen=True)

    jurisdiction_ocdid: str
    name: str


class LawTaskFacts(BaseModel):
    model_config = ConfigDict(frozen=True)

    state: TaskPlace
    statute_stored: bool
    statute_miss: PendingLawIssue | None
    quote_miss: UnverifiedMarksDetail | None
    # Contract: the state's places in run order, pipeline 1 misses only (`LAW_MISSES`).
    place_misses: list[BlockedDownload]
    places_with_misses: int
    in_flight: frozenset[str]


class WaitTask(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal[LawTaskKind.WAIT] = LawTaskKind.WAIT
    places: list[TaskPlace]
    steps: tuple[str, ...] = WAIT_STEPS
    tools: tuple[str, ...] = (GET_NEXT_LAW_TASK,)


class CollectStatuteTask(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal[LawTaskKind.COLLECT_STATUTE] = LawTaskKind.COLLECT_STATUTE
    state: TaskPlace
    steps: tuple[str, ...] = COLLECT_STATUTE_STEPS
    tools: tuple[str, ...] = (GET_LAWS, SAVE_LAWS, CHECK_LAW_MANIFEST, START_UPLOADS, GET_NEXT_LAW_TASK)


class FixStatuteTask(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal[LawTaskKind.FIX_STATUTE] = LawTaskKind.FIX_STATUTE
    state: TaskPlace
    not_read: list[TriedUrl]
    unverified_marks: list[UnverifiedMark]
    steps: tuple[str, ...] = FIX_STATUTE_STEPS
    tools: tuple[str, ...] = (CHECK_LAW_MANIFEST, START_UPLOADS, GET_NEXT_LAW_TASK)


class FindLawTask(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal[LawTaskKind.FIND_LAW] = LawTaskKind.FIND_LAW
    place: BlockedDownload
    places_with_misses: int
    steps: tuple[str, ...] = FIND_LAW_STEPS
    tools: tuple[str, ...] = (SAVE_LAWS, START_UPLOADS, GET_NEXT_LAW_TASK)


class DoneTask(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal[LawTaskKind.DONE] = LawTaskKind.DONE
    state: TaskPlace
    steps: tuple[str, ...] = DONE_STEPS
    tools: tuple[str, ...] = ()


LawTask = Annotated[
    Union[WaitTask, CollectStatuteTask, FixStatuteTask, FindLawTask, DoneTask], Field(discriminator="kind")
]


def next_law_task(facts: LawTaskFacts) -> LawTask:
    if facts.state.jurisdiction_ocdid in facts.in_flight:
        return WaitTask(places=[facts.state])
    if not facts.statute_stored:
        return CollectStatuteTask(state=facts.state)
    if facts.statute_miss is not None or facts.quote_miss is not None:
        return _fix_statute(facts)
    return _place_task(facts)


def _fix_statute(facts: LawTaskFacts) -> FixStatuteTask:
    not_read = facts.statute_miss.detail.tried if facts.statute_miss else []
    unverified_marks = facts.quote_miss.unverified_marks if facts.quote_miss else []
    return FixStatuteTask(state=facts.state, not_read=not_read, unverified_marks=unverified_marks)


def _place_task(facts: LawTaskFacts) -> LawTask:
    waiting: list[TaskPlace] = []
    for download in facts.place_misses:
        if download.jurisdiction_ocdid not in facts.in_flight:
            return FindLawTask(place=download, places_with_misses=facts.places_with_misses)
        waiting.append(TaskPlace(jurisdiction_ocdid=download.jurisdiction_ocdid, name=download.jurisdiction_name))
    if waiting:
        return WaitTask(places=waiting)
    return DoneTask(state=facts.state)


def places_to_collect(saves: list[LawSave]) -> list[str]:
    places: list[str] = []
    for save in saves:
        if save.jurisdiction_ocdid in places:
            continue
        if parse_jurisdiction_ocdid(save.jurisdiction_ocdid).level == JurisdictionLevel.STATE:
            continue
        places.append(save.jurisdiction_ocdid)
    return places
