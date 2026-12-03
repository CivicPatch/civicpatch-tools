-- `no_roster_found` and `domain_inactive` carry a roster miss (core/pipeline_run_issues/issue.py `MissIssue`).
-- Rows filed before it name nothing tried, so they get an empty list; a settled run's `last_seen` stays.

BEGIN;

UPDATE pipeline_run_issues
SET data = data || jsonb_build_object('missing', 'roster', 'tried', '[]'::jsonb, 'skipped_urls', '[]'::jsonb)
WHERE issue_type IN ('no_roster_found', 'domain_inactive') AND NOT data ? 'missing';

COMMIT;
