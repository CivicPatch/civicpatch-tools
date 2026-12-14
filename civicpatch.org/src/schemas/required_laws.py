from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from shared.schemas import LawKind
from shared.utils.id_utils import refuse_unknown_state

MAX_RULES = 100


class RequiredLaw(BaseModel):
    model_config = ConfigDict(frozen=True)

    state: Annotated[str, AfterValidator(refuse_unknown_state)]
    lsad: str = Field(min_length=1, pattern=r"^\S+$")
    kind: LawKind
    citation: str = Field(min_length=1)
