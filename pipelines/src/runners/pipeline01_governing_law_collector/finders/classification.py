from ..schemas import FinderAnswer, LawUrl
from shared.schemas import FoundBy


def find(statutes: list[LawUrl]) -> FinderAnswer:
    """A state with no law block in its config: no search, the statutes alone."""
    return FinderAnswer(found_by=FoundBy.CLASSIFICATION, classification=None, law_urls=statutes)
