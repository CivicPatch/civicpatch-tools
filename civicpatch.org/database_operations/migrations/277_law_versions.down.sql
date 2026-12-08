BEGIN;

UPDATE activity
SET changes = replace(
    replace(changes::text, '"law_version_ids": ', '"source_page_ids": '),
    '"law_version_id": ',
    '"source_page_id": '
)::jsonb
WHERE changes::text LIKE '%"law_version_id%';

UPDATE jurisdictions
SET extras_organizations = replace(extras_organizations::text, '"law_version_id": ', '"source_page_id": ')::jsonb
WHERE extras_organizations::text LIKE '%"law_version_id": %';

UPDATE jurisdictions
SET extras_governing_law = replace(extras_governing_law::text, '"law_version_ids": ', '"source_page_ids": ')::jsonb
WHERE extras_governing_law::text LIKE '%"law_version_ids": %';

DO $$
DECLARE
    new_name text;
BEGIN
    IF to_regclass('law_versions') IS NULL THEN
        RETURN;
    END IF;
    FOREACH new_name IN ARRAY ARRAY[
        'law_versions_pkey',
        'law_versions_source_url_check',
        'law_versions_jurisdiction_ocdid_fkey'
    ]
    LOOP
        IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = new_name AND conrelid = 'law_versions'::regclass) THEN
            EXECUTE format(
                'ALTER TABLE law_versions RENAME CONSTRAINT %I TO %I',
                new_name,
                'governing_law_source_pages_' || substr(new_name, length('law_versions_') + 1)
            );
        END IF;
    END LOOP;
END $$;

ALTER INDEX IF EXISTS law_versions_jurisdiction_ocdid_idx RENAME TO governing_law_source_pages_jurisdiction_ocdid_idx;

ALTER TABLE IF EXISTS law_versions RENAME TO governing_law_source_pages;

COMMIT;
