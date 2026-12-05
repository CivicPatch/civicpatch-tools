"""Raw label -> role, division, other designations, unmatched text.

A longest-match gazetteer cascade: match spans against the known alias tables, consume what
matched, and let the next pass see only what survives. Designations run before roles because
they are a closed vocabulary requiring a value, so they are the hardest to be wrong about. Nothing is invented and nothing is discarded — text
the parser cannot classify survives as `unmatched` so triage can act on it later, rather than being dropped the way `normalize_designations` drops
"(North)" today.

Lives in `shared` because cp.org does the decomposing; the pipeline calls it transiently to
make crawl/keep decisions and throws the result away.
"""

import re
from typing import Dict, List, Optional, Tuple

from pydantic import BaseModel
from shared.utils import config_utils
from shared.utils.divisions import (
    format_division,
    jurisdiction_ocdid_to_division_ocdid,
)
from shared.utils.taxonomy import Taxonomy, lookup_key, normalize_word, role_sort_key

_EDGE_PUNCTUATION = re.compile(r"^\W+|\W+$")
# Left behind when the offices either side of them are consumed ("Mayor Pro Tem and Council
# Member"); the pipeline also joins a person's held posts with it.
_JOINING_WORDS = frozenset({"and"})
# Tie the text after them to the office before them: "Commissioner of Police" is one portfolio.
_QUALIFYING_WORDS = frozenset({"of", "for"})

# Wards and districts are named by direction as often as by number, in either word order
# ("Ward East", "North Ward"). A closed set, so it can be trusted before the key where an
# open-ended rule cannot.
_CARDINALS = frozenset(
    {
        "north",
        "south",
        "east",
        "west",
        "northeast",
        "northwest",
        "southeast",
        "southwest",
        "central",
    }
)


class Division(BaseModel):
    designation: str  # canonical designation key, e.g. "ward"
    value: str  # e.g. "3", "east"


class ParsedLabel(BaseModel):
    # The highest-priority of `roles`, or None when nothing in the text resolves to a known
    # role. Priority, not position: a label naming two offices must give the same answer
    # whichever order they appear in.
    role: Optional[str] = None
    # Every role the label names, in the order the text gives them. A well-formed label names
    # one — two means the extractor did not split a person's offices into separate records,
    # and the loser must survive here rather than be dropped, since whether it becomes a
    # second post is still an open question.
    roles: List[str] = []
    # Each of `roles` -> the label's own words for it, as written: "Selectperson", not the role's label.
    role_words: Dict[str, str] = {}
    division: Optional[Division] = None
    divisions: List[Division] = []
    # Designations that name no division — "Place 3", "Position 2", "At-Large A". They pick out
    # one office within a body, so they belong on `posts.label`, not the division.
    other_designations: List[str] = []
    # Text that matched no alias, in original case — vocabulary we do not have yet. Named
    # for what the parser established, not for what happens next: triage may promote some to
    # a role or a post, and the text alone cannot say which. Empty means the label was understood.
    unmatched: List[str] = []


class _Word(BaseModel):
    key: str  # normalized, for matching
    token: int  # index of the original whitespace-token it came from
    text: str  # this word as the label writes it: one piece of a hyphenated token


def _words(label: str) -> List[_Word]:
    """Match-keys paired with the original token they came from.

    One token can yield two keys ("At-Large" -> "at", "large") because `lookup_key` turns
    hyphens into spaces, so the mapping is many-to-one and the token index is what lets
    unmatched be rebuilt from the untouched original text.
    """
    words: List[_Word] = []
    for index, token in enumerate(label.split()):
        cleaned = _EDGE_PUNCTUATION.sub("", token)
        for key, text in zip(lookup_key(cleaned).split(), cleaned.replace("-", " ").split()):
            words.append(_Word(key=key, token=index, text=text))
    return words


def _written(matched: List[_Word]) -> str:
    """The matched words as the label writes them, only the matched pieces of a hyphenated token:
    "Councilmember" from "Councilmember-At-Large", "Pro-Tem" whole."""
    tokens = dict.fromkeys(word.token for word in matched)
    return " ".join("-".join(word.text for word in matched if word.token == token) for token in tokens)


def _find_alias(
    words: List[_Word], aliases: Dict[str, str], start: int = 0
) -> Optional[Tuple[str, int, int]]:
    """Longest alias match at or after `start`, as (canonical, first_word, last_word)."""
    for first in range(start, len(words)):
        for last in range(len(words), first, -1):
            key = " ".join(w.key for w in words[first:last])
            if key in aliases:
                return (aliases[key], first, last - 1)
    return None


def _value_index(
    words: List[_Word],
    first: int,
    last: int,
    taxonomy: Taxonomy,
    aliases: Dict[str, str],
    used_tokens: set,
) -> Optional[int]:
    """Index of the single word acting as the designation's value, if there is one.

    Exactly one word: "Ward 3" and "Ward East" are divisions, "Ward 3 President" is not —
    trailing text belongs to the role or to unmatched, never to the identifier.

    Either side of the key, because "3rd Ward" and "North Ward" are as real as "Ward 3".
    Before wins the tie: "Place 2 (West Ward) and Mayor Pro-Tem" would otherwise read the
    conjunction as the value, which cost `ward:west` on real model output.

    A word an earlier designation already consumed is not available, in either direction. The
    `before` branch reaches backwards into text the cascade has already passed, so without this
    "Council Member Position 8 (Citywide, …)" read the 8 twice — once as Position's value and
    again as Citywide's — and produced both "Position 8" and a phantom "At-Large 8" for one
    office.
    """
    before = first - 1
    if (
        before >= 0
        and words[before].token not in used_tokens
        and _is_value(words[before].key)
    ):
        return before

    after = last + 1
    if after < len(words) and words[after].token not in used_tokens:
        key = words[after].key
        if _is_value(key) and key not in aliases and key not in taxonomy.role_aliases:
            return after
    return None


def _designation_value(word: str) -> str:
    """The stored form of a designation's value.

    Leading zeros are dropped because the value composes a published ocdid: "Ward 03"
    and "Ward 3" are one division, and minting both leaves two ids nothing can tell
    apart afterwards. `normalize_word` handles ordinals and roman numerals but not
    this, since it also builds match keys where "03" and "3" are already the same.
    """
    value = normalize_word(word)
    if not value.isdigit():
        return value
    stripped = value.lstrip("0")
    return stripped or "0"


def _is_value(key: str) -> bool:
    """A number, a cardinal direction, or a single letter — the three closed sets a real
    designation value comes from ("Ward 3", "District IV", "North Ward", "At-Large A").

    Deliberately closed. Accepting any word instead read "District Attorney" as
    `district:attorney` and published it as an OCD division id for a county prosecutor.
    """
    return (
        normalize_word(key).isdigit()
        or key in _CARDINALS
        or (len(key) == 1 and key.isalpha())
    )


def _qualifies_a_role(tokens: List[str], index: int, used_tokens: set, role_spans: Dict[int, List[int]]) -> bool:
    """"of"/"for" right after a role's words, no comma between, and before more leftover text."""
    return (
        _EDGE_PUNCTUATION.sub("", tokens[index]).lower() in _QUALIFYING_WORDS
        and index - 1 in role_spans
        and tokens[index - 1][-1].isalnum()
        and index + 1 < len(tokens)
        and index + 1 not in used_tokens
    )


def _unmatched(label: str, used_tokens: set, role_spans: Dict[int, List[int]]) -> List[str]:
    """Contiguous runs of unmatched original tokens, in order and in original case.

    Runs rather than one joined string: "Foo Ward 3 Bar" leaves two unrelated fragments, and
    joining them would produce one nonsense term instead of two real ones.

    Pure punctuation ends a run without joining it: a separator left behind by removing what
    it separated ("Council Member - Place 3" -> "-") is not surviving text. The same holds at
    a run's own edges — "(Central Seattle)" is the text plus its decoration.

    Case is preserved: it is what a curator searches the source page for.

    A joining word at a run's edge goes the same way; inside a run ("Parks and Recreation") it
    is part of the term.

    A run qualifying the role before it keeps the role's words: "Commissioner of Police", not
    "of Police". The role is still read as the role.
    """
    tokens = label.split()
    runs: List[str] = []
    current: List[str] = []
    for index, token in enumerate(tokens):
        if index not in used_tokens and _EDGE_PUNCTUATION.sub("", token):
            if not current and _qualifies_a_role(tokens, index, used_tokens, role_spans):
                current = [tokens[role_token] for role_token in role_spans[index - 1]]
            current.append(token)
            continue
        if current:
            runs.append(" ".join(current))
            current = []
    if current:
        runs.append(" ".join(current))
    trimmed = [_without_joining_edges(_EDGE_PUNCTUATION.sub("", run)) for run in runs]
    return [run for run in trimmed if run]


def _without_joining_edges(run: str) -> str:
    words = run.split()
    while words and words[0].lower() in _JOINING_WORDS:
        words = words[1:]
    while words and words[-1].lower() in _JOINING_WORDS:
        words = words[:-1]
    return _EDGE_PUNCTUATION.sub("", " ".join(words))


# Punctuation a source uses to list several things in one label. Splitting on it before
# matching removes adjacency across the boundary, so a value cannot be claimed by a keyword on
# the other side of a parenthesis.
#
# Safe by construction: none of the live taxonomy's 150 role aliases, 36 role labels or 8
# designations contains any of these, so no split can break a match that used to work.
_SEGMENT_BOUNDARY = re.compile(r"[();/]")


def _segments(label: str) -> List[str]:
    """The label's parts, or the whole label when it has no boundary in it.

    A label with no delimiter yields exactly one segment, so the single-part case is the old
    behaviour rather than a special case beside it.
    """
    return [part.strip() for part in _SEGMENT_BOUNDARY.split(label) if part.strip()]


def parse_label(label: str, taxonomy: Taxonomy) -> ParsedLabel:
    """Parse each part the source listed, then answer once for the whole label.

    Per-segment because matching is adjacency-based: a value belongs to the keyword next to it,
    and "next to" has to stop at a comma or a parenthesis. `Clerk/Treasurer` resolved to no role
    at all before this, because neither half was adjacent to anything the matcher could use.
    """
    parts = [_parse_segment(part, taxonomy) for part in _segments(label)]

    roles: List[str] = []
    role_words: Dict[str, str] = {}
    divisions: List[Division] = []
    other_designations: List[str] = []
    unmatched: List[str] = []
    for part in parts:
        for role in part.roles:
            if role not in roles:
                roles.append(role)
                role_words[role] = part.role_words[role]
        for division in part.divisions:
            if division not in divisions:
                divisions.append(division)
        for designation in part.other_designations:
            if designation not in other_designations:
                other_designations.append(designation)
        for text in part.unmatched:
            if text not in unmatched:
                unmatched.append(text)

    # Recomputed over the union, not taken from a segment: "whichever office ranks highest"
    # and "whichever division is the identifier" are answers about the whole label, and a
    # segment only ever saw its own part of it.
    return ParsedLabel(
        role=_highest_priority(roles, taxonomy),
        roles=roles,
        role_words=role_words,
        division=_primary_division(divisions),
        divisions=divisions,
        other_designations=other_designations,
        unmatched=unmatched,
    )


def parse_label_preferring(
    label: str, taxonomy: Taxonomy, preferred_roles: List[str]
) -> ParsedLabel:
    """`parse_label`, but a preferred role the label names wins over a higher-ranked one that is
    not preferred: "Chairman, Board of Selectmen" is a Select Board Member when the jurisdiction's
    posts are Select Board posts, not a generic Chair. Taxonomy priority still ranks within each
    group, and the label resolves as `parse_label` would when it names no preferred role."""
    parsed = parse_label(label, taxonomy)
    preferred = [role for role in parsed.roles if role in preferred_roles]
    if not preferred:
        return parsed
    return parsed.model_copy(update={"role": _highest_priority(preferred, taxonomy)})


def _parse_segment(label: str, taxonomy: Taxonomy) -> ParsedLabel:
    words = _words(label)
    designation_aliases = taxonomy.designation_aliases
    configs = config_utils.get_designations()

    used: set = set()
    divisions: List[Division] = []
    other_designations: List[str] = []

    found = _find_alias(words, designation_aliases)
    while found:
        canonical, first, last = found
        value_index = _value_index(
            words, first, last, taxonomy, designation_aliases, used
        )
        span = list(range(first, last + 1))
        if value_index is not None:
            span.append(value_index)
            value = _designation_value(words[value_index].key)
            if configs.get(canonical, {}).get("is_division"):
                found_division = Division(designation=canonical, value=value)
                if found_division not in divisions:
                    divisions.append(found_division)
            else:
                other_designations.append(f"{canonical.title()} {value.title()}")
        elif configs.get(canonical, {}).get("is_valueless"):
            # Consumed and recorded nowhere, deliberately. A valueless designation says
            # only that the post covers the whole jurisdiction, which the division
            # already carries — keeping "At-Large" would put it in the post label and
            # split one seat into two posts. "At-Large A" takes the branch above, where
            # the value is the thing that tells two posts apart.
            pass
        else:
            # A keyword with no valid value is not a designation. Leaving the tokens
            # unconsumed sends them to `unmatched`, where an unknown office belongs.
            found = _find_alias(words, designation_aliases, start=last + 1)
            continue
        used.update(words[i].token for i in span)
        found = _find_alias(words, designation_aliases, start=max(span) + 1)

    roles: List[str] = []
    role_words: Dict[str, str] = {}
    # Each role's original tokens, by its last token: what a qualifier after it attaches to.
    role_spans: Dict[int, List[int]] = {}
    role_match = _find_alias(words, taxonomy.role_aliases)
    while role_match:
        canonical, first, last = role_match
        span = sorted({words[i].token for i in range(first, last + 1)})
        if canonical not in roles:
            roles.append(canonical)
            role_words[canonical] = _written(words[first : last + 1])
        used.update(span)
        role_spans[span[-1]] = span
        role_match = _find_alias(words, taxonomy.role_aliases, start=last + 1)

    return ParsedLabel(
        role=_highest_priority(roles, taxonomy),
        roles=roles,
        role_words=role_words,
        division=_primary_division(divisions),
        divisions=divisions,
        other_designations=other_designations,
        unmatched=_unmatched(label, used, role_spans),
    )


def _primary_division(divisions: List[Division]) -> Optional[Division]:
    """A numbered division wins over a named one: "District 1 (East Ward)" is one division under an
    official identifier and a local nickname, and the number is the identifier. An ocdid
    needs a single answer, and taking the last one found made it depend on word order.

    Ties keep page order, where the primary is normally stated first.
    """
    if not divisions:
        return None
    return next(
        (division for division in divisions if division.value.isdigit()), divisions[0]
    )


def _highest_priority(roles: List[str], taxonomy: Taxonomy) -> Optional[str]:
    """Lowest priority index wins: Mayor Pro Tem outranks Council Member wherever each sits
    in the string. `role_sort_key` already ranks unknown roles last and breaks ties by name,
    so the answer does not depend on dict ordering."""
    if not roles:
        return None
    return min(roles, key=lambda role: role_sort_key(role, taxonomy))


def division_ocdid(parsed: ParsedLabel, jurisdiction_ocdid: str) -> str:
    """Never empty: a label naming no division belongs to the jurisdiction's own."""
    base = jurisdiction_ocdid_to_division_ocdid(jurisdiction_ocdid)
    if not parsed.division:
        return base
    return format_division(base, parsed.division.designation, parsed.division.value)
