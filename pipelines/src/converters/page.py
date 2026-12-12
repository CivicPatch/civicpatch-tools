from pydantic import BaseModel


class FetchedPage(BaseModel):
    """A file as it arrived, downloaded or uploaded: where from, its label, and its bytes."""

    url: str
    content_type: str
    body: bytes
    by_browser: bool
