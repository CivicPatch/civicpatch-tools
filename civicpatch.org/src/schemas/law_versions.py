from pydantic import BaseModel, model_validator
from shared.schemas import LawPartLink


class LawPartsRequest(BaseModel):
    """A law's table of contents as a run read it, in its order: the law's parts from now on."""

    parts: list[LawPartLink]
    pipeline_run_id: str

    @model_validator(mode="after")
    def refuse_a_repeated_url(self) -> "LawPartsRequest":
        urls = [part.url for part in self.parts]
        if len(set(urls)) != len(urls):
            raise ValueError("a table of contents lists each part once: a url is repeated")
        return self
