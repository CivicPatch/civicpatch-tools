import pytest
from converters import pdf


@pytest.fixture(autouse=True)
def pdf_text_layer_only(monkeypatch):
    # Constraint: docling's models stay out of the unit layer; tests/integration/converters reads with docling.
    monkeypatch.setattr(pdf, "layout_text", lambda _body: "")
