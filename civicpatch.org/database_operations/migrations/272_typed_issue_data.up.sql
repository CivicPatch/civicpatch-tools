-- Each issue type now has one data shape (core/pipeline_run_issues/issue.py); rows filed before that are brought
-- to it. Types no code files any more are notices whose moves the jurisdiction registry already records.

BEGIN;

DELETE FROM pipeline_run_issues
WHERE issue_type IN ('no_mayor', 'domain_redirected', 'domain_inactive_fixed', 'dead_url', 'domain_navigation_timeout');

-- A raw exception message once filed as the type: a pipeline error saying that message. A run that already
-- has a pipeline error keeps that one.
UPDATE pipeline_run_issues issue
SET issue_type = 'pipeline_error', data = issue.data || jsonb_build_object('error', issue.issue_type)
WHERE issue.issue_type NOT IN (
    'pipeline_error', 'cost_cap_reached', 'fewer_than_expected', 'governing_law_not_found', 'source_blocked',
    'no_governing_law', 'no_roster_found', 'domain_inactive', 'domain_navigation_error'
)
AND NOT EXISTS (
    SELECT 1 FROM pipeline_run_issues other
    WHERE other.pipeline_run_id = issue.pipeline_run_id AND other.issue_type = 'pipeline_error'
);
DELETE FROM pipeline_run_issues
WHERE issue_type NOT IN (
    'pipeline_error', 'cost_cap_reached', 'fewer_than_expected', 'governing_law_not_found', 'source_blocked',
    'no_governing_law', 'no_roster_found', 'domain_inactive', 'domain_navigation_error'
);

-- Matches UNKNOWN_FAILURE in core/pipeline_run_issues/failures.py.
UPDATE pipeline_run_issues
SET data = data || jsonb_build_object('error', 'the run ended in error without saying why')
WHERE issue_type = 'pipeline_error' AND NOT data ? 'error';

UPDATE pipeline_run_issues
SET data = (data - 'last_status' - 'last_progress')
    || jsonb_build_object('last_seen', jsonb_build_object('status', data->'last_status', 'progress', data->'last_progress'))
WHERE data ? 'last_status';

COMMIT;
