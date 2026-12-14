from typing import List

from shared.schemas import GovernmentForm, JurisdictionLevel
from shared.utils.government_forms import GOVERNMENT_FORM_DESCRIPTIONS


def governing_sections_prompt() -> str:
    return """
    Below are the section headings of a municipal or county charter or statute, one per line, each
    after an id like H0017 (the id is not the section number), grouped under their subchapters.

    Which sections say how the governing body is composed and elected, how the chief executive is
    chosen, how the governing body picks its presiding officers, who presides at a town or village
    meeting, and how the jurisdiction's other officers are elected or appointed? Appointments are
    often listed under the powers and duties of the governing body, the chief executive or the
    manager, so include those sections; include any section whose heading names an office (Clerk,
    Treasurer, Assessor, Attorney), and every section of a subchapter about officers, whatever its
    heading. Include a section when in doubt. Leave out finance, utilities, boards and
    commissions, and other procedure.

    Return {"sections": [...]} with the ids exactly as written, for example "H0017".
    """


def law_parts_prompt(law: str) -> str:
    return f"""
    The page whose links follow is the table of contents of {law}. Each line is one link: an id like L0007, the
    url, the link text.

    Which links lead to a part of that law's own text: an article, chapter, title, section, adopted amendment or
    measure, or a document holding them? Leave out navigation and menus, news, forms, agendas, minutes, other
    laws and other places' pages. If the page holds the whole law itself and links to no parts, answer none.

    Return {{"links": [...]}} with the ids exactly as written, for example "L0007".
    """


def governing_law_reader_prompt() -> str:
    return """
    You read the laws that govern a municipality or county, its own and its state's, and answer
    one question about them. Each kind of law is given under its own heading: "# Charter",
    "# Optional plan", "# Ballot measures" and "# Code" are the place's own, and they govern;
    "# Statutes" and "# Constitution" are the state's, and apply where the place's own say
    nothing. Answer only from the text. Never answer from what such governments usually do.

    How an office is filled, as the text says:
    - elected_by_voters: the voters elect or choose the person to that office, as a town or
      village does at its annual meeting. An office the text calls elected, without naming who
      elects it, is this.
    - elected_by_members: a body chooses one of its own members for it (a chair, a mayor chosen
      by the council), whatever verb the text uses: "appoint from among the board" is this.
    - appointed: a body or officer appoints, hires or employs the person, who need not be one of
      its members.
    - not_stated: the text names the office but not how it is filled.

    The quote must be copied exactly from the text: one continuous passage, a few words to a
    sentence, from the clause that answers the question. Never join separate passages and never
    shorten one with "..." or "[...]". Prefer a short quote. If the text does not answer, say so;
    do not guess.

    IMPORTANT: Return only valid JSON. Do not include any other text.
    """


def governing_role_question(role_label: str, organization_name: str, names: List[str]) -> str:
    return f"""
    Question: does this law establish the office of {role_label}, by that name or another, and
    how is it filled? It is asked for as part of the {organization_name}; an office the law makes
    an officer of the town, city, village or county itself counts too.{_other_names(role_label, names)}

    Return {{"established": ..., "label": ..., "filled_by": ..., "maximum_memberships": ...,
    "quote": ...}}: established false, label "", filled_by "not_stated", maximum_memberships
    null and quote "" when the law does not establish it; otherwise label is the office's name as
    the law writes it, and maximum_memberships the number of people who hold it when the law
    states one, else null.
    """


def _other_names(role_label: str, names: List[str]) -> str:
    others = [name for name in names if name.lower() != role_label.lower()]
    if not others:
        return ""
    listed = ", ".join(f'"{name}"' for name in others)
    return f"""
    The law may write it as any of: {listed}."""


def governing_role_question_again(role_label: str, organization_name: str, names: List[str], rejected_quotes: List[str]) -> str:
    rejected = "\n".join(f'    - "{quote}"' for quote in rejected_quotes)
    return governing_role_question(role_label, organization_name, names) + f"""
    Earlier answers quoted these passages, and none of them names the office of {role_label}, as
    the law writes it, together with how it is filled:
{rejected}
    Quote a different passage that names both, if the law has one.
    """


# Constraint: in a county, `commission` is one board with no separate executive.
COUNTY_GOVERNMENT_FORM_DESCRIPTIONS: dict[GovernmentForm, str] = {
    GovernmentForm.COMMISSION: "one elected board (commission, board of supervisors, commissioners "
    "court, police jury, legislature) and no separately elected executive",
    GovernmentForm.COUNCIL_MANAGER: "one elected board with an appointed administrator or manager",
    GovernmentForm.COUNTY_EXECUTIVE: "an elected board plus a separately elected county executive, "
    "mayor or parish president who does not sit on it",
    GovernmentForm.COUNTY_COURT: GOVERNMENT_FORM_DESCRIPTIONS[GovernmentForm.COUNTY_COURT],
}

_MAYOR_COUNCIL_TEST = (
    "The test between mayor_council and the one-board forms: does the chief executive sit and "
    "vote on the governing body? If they do, it is not mayor_council."
)
_TOWNSHIP_BOARD_TEST = (
    "Township committees, boards of supervisors or trustees, and New York towns and villages are township_board."
)
_COUNTY_TEST = (
    "A presiding county judge or chair who sits and votes on the board still counts as commission."
)
# Constraint: an elected county judge is what tells county_court from commission.
_COUNTY_COURT_TEST = (
    "A board led by an elected county judge who presides and votes is county_court; a board whose "
    "chair is one of its commissioners is commission."
)


GOVERNMENT_FORM_NOT_SETTLED = "not_settled"


def governing_form_question(choices: List[GovernmentForm], level: JurisdictionLevel) -> str:
    """Contract: the quote is checked for an office or body of the form answered."""
    county = level == JurisdictionLevel.COUNTIES
    descriptions = COUNTY_GOVERNMENT_FORM_DESCRIPTIONS if county else GOVERNMENT_FORM_DESCRIPTIONS
    listed = "\n".join(f"    - {form.value}: {descriptions[form]}" for form in choices)
    return f"""
    Question: which of these forms of government does this law give the place? Each is listed as
    its id, then what sets it apart:
{listed}

    {_form_test(choices, level)}

    Return {{"government_form": ..., "quote": ...}}: government_form is one id listed above, and
    quote the clause that sets up the office or body that decides it, such as an elected mayor, an
    appointed manager or a select board. The quote must be copied exactly from the text: one
    continuous passage, never separate passages joined or one shortened with "..." or "[...]".
    When the law does not settle it, government_form is "{GOVERNMENT_FORM_NOT_SETTLED}" and quote "".
    """


def _form_test(choices: List[GovernmentForm], level: JurisdictionLevel) -> str:
    """Invariant: a form not offered is never named."""
    if level == JurisdictionLevel.COUNTIES:
        return _COUNTY_COURT_TEST if GovernmentForm.COUNTY_COURT in choices else _COUNTY_TEST
    tests: List[str] = []
    if GovernmentForm.MAYOR_COUNCIL in choices:
        tests.append(_MAYOR_COUNCIL_TEST)
    if GovernmentForm.TOWNSHIP_BOARD in choices:
        tests.append(_TOWNSHIP_BOARD_TEST)
    return " ".join(tests)


def governing_presiding_question(organization_name: str, candidates: List[tuple[str, List[str]]]) -> str:
    listed = "\n".join(f"    - {role_id}: {', '.join(names)}" for role_id, names in candidates)
    return f"""
    Question: which of these offices of the {organization_name} does this law establish, and how
    is each filled? An office the law makes an officer of the town, city, village or county itself counts
    too. Each is listed as its id, then the names it may go by:
{listed}

    Return {{"offices": [{{"role_id": ..., "label": ..., "filled_by": ..., "maximum_memberships":
    ..., "quote": ...}}]}}, one entry per office the law establishes and none for the others, an
    empty list when it establishes none. role_id is the id listed above; label is the office's
    name as the law writes it; maximum_memberships the number of people who hold it when the law
    states one, else null. Each quote is its own office's clause.
    """
