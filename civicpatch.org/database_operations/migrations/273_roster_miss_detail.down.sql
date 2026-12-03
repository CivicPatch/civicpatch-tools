-- Takes the roster miss off both types. Urls a run sent after the up migration go with it.

BEGIN;

UPDATE pipeline_run_issues
SET data = data - 'missing' - 'tried' - 'skipped_urls'
WHERE issue_type IN ('no_roster_found', 'domain_inactive');

COMMIT;
