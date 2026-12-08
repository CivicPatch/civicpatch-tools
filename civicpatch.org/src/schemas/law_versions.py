from pydantic import BaseModel
from shared.schemas import LawKind


class LawVersionRequest(BaseModel):
    source_url: str
    kind: LawKind
    text: str


class LawVersionReuseRequest(BaseModel):
    source_url: str
    kind: LawKind
