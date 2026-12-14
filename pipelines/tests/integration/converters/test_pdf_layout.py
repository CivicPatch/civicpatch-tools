from pathlib import Path

import pytest
from converters import pdf

pytestmark = pytest.mark.integration

FIXTURES = Path(__file__).parent / "fixtures"


def test_a_pdf_paragraph_the_page_wraps_is_one_line_under_its_own_heading():
    """Constraint: pipeline 2 checks a quote against one line, and a text layer breaks paragraphs at the page width."""
    lines = pdf.to_markdown((FIXTURES / "charter_wrapped_page.pdf").read_bytes()).splitlines()

    assert "## § 4. Mayor and board of aldermen" in lines
    assert any(
        "The board of aldermen shall consist of fifteen aldermen, sitting and acting together as a single body. The mayor"
        " and six aldermen shall be chosen by the qualified voters of the city at large" in line
        for line in lines
    )
    assert any("Speaker of the House & a." in line for line in lines)
