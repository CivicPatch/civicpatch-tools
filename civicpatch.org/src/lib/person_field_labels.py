"""The person field labels the editor shows, from the file the frontend bundles."""

from functools import cache
from pathlib import Path

from pydantic import TypeAdapter

LABELS_FILE = Path(__file__).parent.parent / "frontend" / "components" / "fields" / "person-field-labels.json"

_LABELS = TypeAdapter(dict[str, str])


@cache
def read_person_field_labels() -> dict[str, str]:
    return _LABELS.validate_json(LABELS_FILE.read_text())
