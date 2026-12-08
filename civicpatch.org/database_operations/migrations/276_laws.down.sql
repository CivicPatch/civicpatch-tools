BEGIN;

UPDATE activity
SET changes = jsonb_set(
    changes,
    '{fields}',
    (
        SELECT jsonb_agg(
            CASE WHEN field ->> 'field' = 'law' THEN jsonb_set(field, '{field}', '"law_source"') ELSE field END
            ORDER BY position
        )
        FROM jsonb_array_elements(changes -> 'fields') WITH ORDINALITY AS fields(field, position)
    )
)
WHERE changes @> '{"fields": [{"field": "law"}]}';

UPDATE pipeline_run_issues
SET data = (data - 'laws') || jsonb_build_object('law_sources', data -> 'laws')
WHERE data ? 'laws';

DO $$
DECLARE
    new_name text;
BEGIN
    IF to_regclass('laws') IS NULL THEN
        RETURN;
    END IF;
    FOREACH new_name IN ARRAY ARRAY[
        'laws_pkey',
        'laws_jurisdiction_ocdid_kind_url_key',
        'laws_check',
        'laws_check1',
        'laws_listed_by_check',
        'laws_listed_by_url_check',
        'laws_url_check',
        'laws_added_by_user_id_fkey',
        'laws_jurisdiction_ocdid_fkey'
    ]
    LOOP
        IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = new_name AND conrelid = 'laws'::regclass) THEN
            EXECUTE format(
                'ALTER TABLE laws RENAME CONSTRAINT %I TO %I',
                new_name,
                'law_sources_' || substr(new_name, length('laws_') + 1)
            );
        END IF;
    END LOOP;
END $$;

ALTER INDEX IF EXISTS laws_listed_by_url RENAME TO law_sources_listed_by_url;

ALTER TABLE IF EXISTS laws RENAME TO law_sources;

COMMIT;
