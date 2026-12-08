-- `governing_law_source_pages` becomes `law_versions`: the table, its constraint and index names,
-- and the keys where they are stored: `source_page_ids` in a governing law, `source_page_id` in an organization's
-- source extras, and both in the activity rows that recorded them. Constraints are guarded as in 222.

BEGIN;

ALTER TABLE IF EXISTS governing_law_source_pages RENAME TO law_versions;

ALTER INDEX IF EXISTS governing_law_source_pages_jurisdiction_ocdid_idx RENAME TO law_versions_jurisdiction_ocdid_idx;

DO $$
DECLARE
    old_name text;
BEGIN
    FOREACH old_name IN ARRAY ARRAY[
        'governing_law_source_pages_pkey',
        'governing_law_source_pages_source_url_check',
        'governing_law_source_pages_jurisdiction_ocdid_fkey'
    ]
    LOOP
        IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = old_name AND conrelid = 'law_versions'::regclass) THEN
            EXECUTE format(
                'ALTER TABLE law_versions RENAME CONSTRAINT %I TO %I',
                old_name,
                'law_versions_' || substr(old_name, length('governing_law_source_pages_') + 1)
            );
        END IF;
    END LOOP;
END $$;

-- The keys sit at different depths, so they are replaced in the text; the leading quote keeps
-- `unchanged_since_source_page_id` and `read_source_page_id` out of it.
UPDATE jurisdictions
SET extras_governing_law = replace(extras_governing_law::text, '"source_page_ids": ', '"law_version_ids": ')::jsonb
WHERE extras_governing_law::text LIKE '%"source_page_ids": %';

UPDATE jurisdictions
SET extras_organizations = replace(extras_organizations::text, '"source_page_id": ', '"law_version_id": ')::jsonb
WHERE extras_organizations::text LIKE '%"source_page_id": %';

UPDATE activity
SET changes = replace(
    replace(changes::text, '"source_page_ids": ', '"law_version_ids": '),
    '"source_page_id": ',
    '"law_version_id": '
)::jsonb
WHERE changes::text LIKE '%"source_page_id%';

COMMIT;
