from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from shared.utils.url_utils import refuse_non_web_url

# Small enough for a chat to keep a page of places and their urls in view; one page is one batch a person approves.
MAX_UPLOAD_LINKS = 10


class DocumentKind(StrEnum):
    """Every `LawKind`, so a law's text keeps its kind, and what a place sends that is not law."""

    CONSTITUTION = "constitution"
    STATUTE = "statute"
    CHARTER = "charter"
    CODE = "code"
    OPTIONAL_PLAN = "optional_plan"
    BALLOT_MEASURE = "ballot_measure"
    # A list of who holds which post.
    ROSTER = "roster"
    MINUTES = "minutes"
    LETTER = "letter"


class ObtainedHow(StrEnum):
    # A person saved it from the web, where a pipeline could not.
    DOWNLOADED = "downloaded"
    EMAILED = "emailed"
    MAILED = "mailed"


class DocumentTag(StrEnum):
    SCANNED = "scanned"
    PARTIAL = "partial"
    CERTIFIED_COPY = "certified_copy"
    DRAFT = "draft"


# A document tagged so is never what a run reads for a law: it is not the law's text as it stands.
NOT_A_LAWS_TEXT = frozenset({DocumentTag.PARTIAL, DocumentTag.DRAFT})


class DocumentDescription(BaseModel):
    """What a person says a file is, sent with it or ahead of it on an upload link."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    title: str = Field(min_length=1)
    kind: DocumentKind
    obtained_how: ObtainedHow
    # The url it is a copy of; none for a file that was never on the web (a clerk's email).
    copy_of_url: str | None = None
    # The law, on the same place, this is the whole text of.
    law_id: str | None = Field(default=None, min_length=1)
    publisher: str | None = Field(default=None, min_length=1)
    # An office, never a person's email.
    obtained_from: str | None = Field(default=None, min_length=1)
    document_date: date | None = None
    current_through: date | None = None
    received_on: date | None = None
    note: str | None = Field(default=None, min_length=1)
    tags: frozenset[DocumentTag] = frozenset()

    @field_validator("copy_of_url")
    @classmethod
    def validate_link(cls, url: str | None) -> str | None:
        return refuse_non_web_url(url)

    @model_validator(mode="after")
    def _a_laws_text_is_whole_and_in_force(self) -> "DocumentDescription":
        if self.law_id is None:
            return self
        refused = sorted(self.tags & NOT_A_LAWS_TEXT)
        if refused:
            raise ValueError(f"a law's text is the whole law in force, never tagged {', '.join(refused)}: leave out law_id")
        return self


class Document(DocumentDescription):
    """A `jurisdiction_documents` row with its tags and the law it is the text of."""

    id: str
    jurisdiction_ocdid: str
    file_blob_id: str
    added_by_user_id: str
    created_at: datetime


class LoggedDocument(BaseModel):
    """What the activity log keeps of a document: every signed-in user reads the log, and documents are private."""

    model_config = ConfigDict(frozen=True)

    id: str
    kind: DocumentKind
    law_id: str | None


class DocumentToUpload(BaseModel):
    """A document a person is about to send the file of."""

    model_config = ConfigDict(frozen=True)

    jurisdiction_ocdid: str = Field(min_length=1)
    description: DocumentDescription
