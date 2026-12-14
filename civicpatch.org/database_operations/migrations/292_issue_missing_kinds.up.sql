BEGIN;

-- `missing: charter` became a kind of law: `missing: law` naming the kind, as pipeline 1's issues now say it.
UPDATE pipeline_run_issues
SET data = jsonb_set(jsonb_set(data, '{missing}', '"law"'), '{missing_kinds}', '["charter"]')
WHERE data->>'missing' = 'charter';

COMMIT;
