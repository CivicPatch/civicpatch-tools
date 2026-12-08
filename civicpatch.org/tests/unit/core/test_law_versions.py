import pytest

from core.law_versions import carries_html

pytestmark = pytest.mark.unit

_TEXT = "# Chapter 3: City of Burlington\n\n§ 1. Corporate existence retained.\n"


def test_markdown_passes_and_a_page_does_not():
    assert not carries_html(_TEXT)
    assert not carries_html("**bold** and [a link](/statutes/title/24APPENDIX) and 3 < 5 > 2")
    assert carries_html("<div class='x'>§ 1.</div>")
    assert carries_html("text</p>")
    assert carries_html("<br>")
