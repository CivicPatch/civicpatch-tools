-- `law_sources` becomes `laws`: the table, its constraint and index names, and the old name
-- where it is stored: a miss issue's `law_sources` key and an activity field change's `law_source`.
-- Constraints have no IF EXISTS form, so each is guarded on pg_constraint, as in 222.

BEGIN;

ALTER TABLE IF EXISTS law_sources RENAME TO laws;

ALTER INDEX IF EXISTS law_sources_listed_by_url RENAME TO laws_listed_by_url;

DO $$
DECLARE
    old_name text;
BEGIN
    FOREACH old_name IN ARRAY ARRAY[
        'law_sources_pkey',
        'law_sources_jurisdiction_ocdid_kind_url_key',
        'law_sources_check',
        'law_sources_check1',
        'law_sources_listed_by_check',
        'law_sources_listed_by_url_check',
        'law_sources_url_check',
        'law_sources_added_by_user_id_fkey',
        'law_sources_jurisdiction_ocdid_fkey'
    ]
    LOOP
        IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = old_name AND conrelid = 'laws'::regclass) THEN
            EXECUTE format(
                'ALTER TABLE laws RENAME CONSTRAINT %I TO %I',
                old_name,
                'laws_' || substr(old_name, length('law_sources_') + 1)
            );
        END IF;
    END LOOP;
END $$;

UPDATE pipeline_run_issues
SET data = (data - 'law_sources') || jsonb_build_object('laws', data -> 'law_sources')
WHERE data ? 'law_sources';

UPDATE activity
SET changes = jsonb_set(
    changes,
    '{fields}',
    (
        SELECT jsonb_agg(
            CASE WHEN field ->> 'field' = 'law_source' THEN jsonb_set(field, '{field}', '"law"') ELSE field END
            ORDER BY position
        )
        FROM jsonb_array_elements(changes -> 'fields') WITH ORDINALITY AS fields(field, position)
    )
)
WHERE changes @> '{"fields": [{"field": "law_source"}]}';

COMMIT;
