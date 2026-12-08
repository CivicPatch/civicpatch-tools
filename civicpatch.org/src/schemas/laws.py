from pydantic import BaseModel, Field, field_validator
from shared.schemas import Law, LawKind
from shared.utils.url_utils import refuse_non_web_url


class LawChange(BaseModel):
    """What a person sets on a law; its source is the route's to stamp, and an edit keeps it."""

    kind: LawKind
    url: str | None = Field(default=None, min_length=1)

    # Here as well as on `Law`, so a bad link is the route's 422 and not a 500 from building the row.
    @field_validator("url")
    @classmethod
    def validate_url(cls, url: str | None) -> str | None:
        return refuse_non_web_url(url)


class SavedLaw(Law):
    """A law as stored: its id names it to update or remove."""

    id: str
    jurisdiction_ocdid: str
    added_by_user_id: str | None = None

    def law(self) -> Law:
        return Law.model_validate(self.model_dump(include=set(Law.model_fields)))
