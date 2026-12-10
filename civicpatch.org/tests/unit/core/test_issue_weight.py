import pytest

from core.issue_weight import ISSUE_WEIGHT
from shared.utils.issue_types import IssueType


@pytest.mark.unit
def test_every_stored_issue_type_is_weighted():
    """An unweighted type silently scores 1. Nothing else notices, so the next person to add a
    type finds out from a misranked queue."""
    assert set(ISSUE_WEIGHT) == set(IssueType)
