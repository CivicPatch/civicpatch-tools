BEGIN;

-- Issues filed with the kind named since 292 read back as `missing: charter` too.
UPDATE pipeline_run_issues
SET data = jsonb_set(data - 'missing_kinds', '{missing}', '"charter"')
WHERE data->>'missing' = 'law' AND data->'missing_kinds' = '["charter"]'::jsonb;

COMMIT;
