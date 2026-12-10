"""Whether a quote from the law supports a claim about a post: the quote is in the text (rule 1),
names the role (rule 2) and names how it is filled (rule 3). The model's quote only locates the
clause; the stored quote is the shortest context around it that passes, verbatim from the text."""

import re

from pydantic import BaseModel
from shared.schemas import QuoteScope, SelectionMethod

_WHITESPACE = re.compile(r"\s+")
# A period ends a sentence when a capital or "(1)" follows, but not after a section number
# ("§ 871."), initials ("V.S.A."), or the session-law abbreviations ("No. M-19 (Adj. Sess.)").
_SENTENCE_END = re.compile(r"(?<![\d§])(?<!\b[A-Z])(?<!\bNo)(?<!\bAdj)(?<!\bSess)(?<!\beff)\.\s+(?=[A-Z(])")
_SECTION_HEADING = re.compile(r"^- \*\*§")
# What the model writes for text it left out of a quote.
_ELISION = re.compile(r"\s*(?:\[\s*(?:\.\.\.|…)\s*\]|\.\.\.|…)\s*")
# Characters the stored markdown escapes with a backslash, which the model's quote leaves out.
_MARKDOWN_ESCAPED = set("\\`*_{}[]()#+-.!|<>")
# Past this a section says too much for its method to be about this role.
WIDEST_QUOTE_CHARS = 1500

METHOD_WORDS: dict[SelectionMethod, tuple[str, ...]] = {
    SelectionMethod.ELECTED_BY_VOTERS: ("elect", "elected", "election", "elections", "elective", "chosen", "vote"),
    # "designate": Oregon charters' word for a board naming its own chair (Lane Sec. 14).
    SelectionMethod.ELECTED_BY_MEMBERS: (
        "elect", "elected", "election", "chosen", "vote", "designate", "designated", "designates",
        "from its number", "from among its members", "from among the board", "from among themselves", "from among their number",
    ),
    SelectionMethod.APPOINTED: ("appoint", "appointed", "appointment", "appoints", "appointive"),
}


def normalise(text: str) -> str:
    return _WHITESPACE.sub(" ", text).strip()


def quote_in_text(quote: str, text: str) -> bool:
    return normalise(quote) in normalise(text)


def role_named_in_quote(quote: str, names: list[str]) -> bool:
    """Case- and spacing-insensitive: "Selectboard" names "select board"."""
    return any(_name_pattern(name).search(quote) for name in names)


def method_named_in_quote(quote: str, method: SelectionMethod) -> bool:
    return any(_phrase_pattern(word).search(quote) for word in METHOD_WORDS[method])


class SupportingQuote(BaseModel):
    text: str
    scope: QuoteScope


def supporting_quote(text: str, locator: str, names: list[str], method: SelectionMethod | None) -> SupportingQuote | None:
    """The sentence around the locator, else its section's body, else that body under its
    heading: the first that names the role and the method. None when the locator is not in the
    text or nothing up to the widest rung passes. With no method, the law establishes the office
    without saying how it is filled, and naming the role is enough."""
    span = _locate(text, locator)
    if span is None:
        return None
    rungs = (
        (QuoteScope.SENTENCE, _sentence(text, span)),
        (QuoteScope.SECTION_BODY, _line(text, span)),
        (QuoteScope.SECTION, _section(text, span)),
    )
    for scope, rung in rungs:
        quote = normalise(rung)
        if len(quote) > WIDEST_QUOTE_CHARS:
            return None
        if role_named_in_quote(quote, names) and (method is None or method_named_in_quote(quote, method)):
            return SupportingQuote(text=quote, scope=scope)
    return None


def _name_pattern(name: str) -> re.Pattern[str]:
    letters = [re.escape(letter) for letter in name.replace(" ", "")]
    return re.compile(r"\b" + r"\s*".join(letters) + r"s?\b", re.IGNORECASE)


def _phrase_pattern(phrase: str) -> re.Pattern[str]:
    return re.compile(r"\b" + r"\s+".join(map(re.escape, phrase.split())) + r"\b", re.IGNORECASE)


def _locate(text: str, locator: str) -> tuple[int, int] | None:
    """Where the locator is, whitespace-insensitive. One shortened with "..." is found when its
    pieces occur in order on one line, a section's body in plan 1's markdown: the model keeps
    eliding, and the pieces still locate the clause."""
    pieces = [piece for piece in _ELISION.split(normalise(locator)) if piece]
    if not pieces:
        return None
    first = _find(text, pieces[0], 0, len(text))
    if first is None or len(pieces) == 1:
        return first
    _, line_end = _line_bounds(text, first)
    end = first[1]
    for piece in pieces[1:]:
        found = _find(text, piece, end, line_end)
        if found is None:
            return None
        end = found[1]
    return first[0], end


def _find(text: str, piece: str, start: int, end: int) -> tuple[int, int] | None:
    match = re.compile(r"\s+".join(_word_pattern(word) for word in piece.split(" "))).search(text, start, end)
    return match.span() if match else None


def _word_pattern(word: str) -> str:
    """`[Repealed.]` finds the stored `\\[Repealed.\\]`."""
    pattern = ""
    for character in word:
        if character in _MARKDOWN_ESCAPED:
            pattern += r"\\?"
        pattern += re.escape(character)
    return pattern


def _line_bounds(text: str, span: tuple[int, int]) -> tuple[int, int]:
    start = text.rfind("\n", 0, span[0]) + 1
    end = text.find("\n", span[1])
    return start, len(text) if end == -1 else end


def _line(text: str, span: tuple[int, int]) -> str:
    start, end = _line_bounds(text, span)
    return text[start:end]


def _sentence(text: str, span: tuple[int, int]) -> str:
    line_start, line_end = _line_bounds(text, span)
    start = line_start
    # Over the whole line: an end's lookahead must see the capital the locator starts with.
    for match in _SENTENCE_END.finditer(text, line_start, line_end):
        if match.end() > span[0]:
            break
        start = match.end()
    # From the locator's last character, so a locator ending in its own period ends there.
    after = _SENTENCE_END.search(text, span[1] - 1, line_end)
    end = after.start() + 1 if after else line_end
    return text[start:end]


def _section(text: str, span: tuple[int, int]) -> str:
    """The body line with the `- **§ N. Heading**` line above it, as plan 1's markdown writes a section."""
    start, end = _line_bounds(text, span)
    heading_start = text.rfind("\n", 0, max(start - 1, 0)) + 1
    heading = text[heading_start:start]
    if _SECTION_HEADING.match(heading):
        return text[heading_start:end]
    return text[start:end]
