from pydantic import BaseModel, Field, field_validator
from shared.utils.url_utils import refuse_non_web_url


class LawPartRequest(BaseModel):
    url: str = Field(min_length=1)
    pipeline_run_id: str

    @field_validator("url")
    @classmethod
    def validate_url(cls, url: str) -> str | None:
        return refuse_non_web_url(url)
