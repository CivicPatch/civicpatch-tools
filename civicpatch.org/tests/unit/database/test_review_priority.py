import pytest

from database.review_priority import issue_count, issue_priority


@pytest.mark.unit
def test_the_score_and_the_count_read_the_runs_pending_issues():
    """Asserted on the SQL text because the alternative is noticing in prod."""
    for sql in (issue_count("c.id"), issue_priority("c.id")):
        assert "FROM pipeline_run_issues" in sql
        assert "'pending'" in sql
