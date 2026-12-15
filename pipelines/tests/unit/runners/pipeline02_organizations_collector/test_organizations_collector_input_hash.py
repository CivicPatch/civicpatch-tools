"""Two places reading the same law and asked the same questions share one input hash; any change
to what is read or asked gives a new one."""

import pytest

from runners.pipeline02_organizations_collector.input_hash import input_hash
from runners.pipeline02_organizations_collector.role_asks import RoleAsk
from runners.pipeline02_organizations_collector.sections import GoverningLawPage, pages_by_kind
from shared.schemas import LawKind

pytestmark = pytest.mark.unit

_STATUTE_URL = "https://legislature.vermont.gov/statutes/fullchapter/24/033"
_STATUTE = GoverningLawPage(id="page-barnard", source_url=_STATUTE_URL, kind=LawKind.STATUTE, text="§ 2646. Town officers. The legal voters shall elect...", form_of_government=None)
_LISTER = RoleAsk(organization_name="Board of Listers", role_id="lister", role_label="Lister", names=["Lister", "Listers"])
_CHAIR = RoleAsk(organization_name="Selectboard", role_id="chair", role_label="Chair", names=["Chair"])


_RULES = ["def citation(): ..."]


def _hash(pages=(_STATUTE,), asks=(_LISTER,), presiding=(_CHAIR,), asks_per_question=2, rules=_RULES) -> str:
    return input_hash(pages_by_kind(list(pages)), list(asks), list(presiding), asks_per_question, rules)


def test_two_towns_reading_one_statute_share_a_hash():
    addison_page = _STATUTE.model_copy(update={"id": "page-addison"})

    assert _hash(pages=[addison_page]) == _hash()


def test_the_same_text_stored_as_another_kind_of_law_changes_the_hash():
    """It is read under another heading, which the model weighs differently."""
    assert _hash(pages=[_STATUTE.model_copy(update={"kind": LawKind.CHARTER})]) != _hash()


@pytest.mark.parametrize(
    "changes",
    [
        {"pages": [_STATUTE.model_copy(update={"text": _STATUTE.text + " Amended."})]},
        {"pages": [_STATUTE.model_copy(update={"source_url": "https://example.org/statute"})]},
        {"asks": [_LISTER.model_copy(update={"role_label": "Board of Listers member"})]},
        {"asks": [_LISTER.model_copy(update={"names": ["Lister"]})]},
        {"presiding": []},
        {"asks_per_question": 3},
        {"pages": [_STATUTE.model_copy(update={"form_of_government": True})]},
    ],
    ids=["page text", "page url", "question", "names", "presiding", "asks per question", "mark"],
)
def test_a_change_to_what_is_read_or_asked_changes_the_hash(changes):
    assert _hash(**changes) != _hash()


def test_a_change_to_verifys_rules_changes_the_hash():
    """A copied answer skips VERIFY, so one decided by older rules must not be copied."""
    assert _hash(rules=["def citation(): return None"]) != _hash()
