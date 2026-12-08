from datetime import datetime

from pydantic import BaseModel, ConfigDict


class Blob(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    bucket: str
    key: str
    sha256: str
    content_type: str
    size_bytes: int
    created_at: datetime
