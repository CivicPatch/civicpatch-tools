"""How much a reviewer should care about each stored issue type. Pure."""

from shared.utils.issue_types import IssueType

ISSUE_WEIGHT = {
    # Any run
    IssueType.PIPELINE_ERROR: 5,
    IssueType.TIME_CAP_REACHED: 5,      # a pipeline error whose cause is known
    # Pipeline 1, governing law
    IssueType.GOVERNING_LAW_NOT_FOUND: 5,
    IssueType.SOURCE_BLOCKED: 5,
    IssueType.FORM_OF_GOVERNMENT_QUOTE_NOT_FOUND: 5,
    # Pipeline 2, organizations
    IssueType.NO_GOVERNING_LAW: 5,
    IssueType.COST_CAP_REACHED: 10,     # the run stopped before it had the roster
    # Pipeline 3, people
    IssueType.FEWER_THAN_EXPECTED: 10,  # the roster is short; publishing retires people
    IssueType.NO_ROSTER_FOUND: 5,
    IssueType.DOMAIN_INACTIVE: 5,
    IssueType.DOMAIN_NAVIGATION_ERROR: 5,
    # Reviewer
    IssueType.USER_REPORTED: 8,         # a person flagged it
}
# A stored issue can still name a type since renamed out of the enum.
UNKNOWN_ISSUE_WEIGHT = 1
