-- Puts a settled run's status back as loose keys. The deleted notices and the rewritten exception messages
-- do not come back: the up migration kept nothing to restore them from.

BEGIN;

UPDATE pipeline_run_issues
SET data = (data - 'last_seen')
    || jsonb_build_object('last_status', data->'last_seen'->'status', 'last_progress', data->'last_seen'->'progress')
WHERE data ? 'last_seen';

COMMIT;
