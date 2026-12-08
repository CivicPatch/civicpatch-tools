BEGIN;

-- A version stored after the up has no `cache_path`, so it cannot survive the NOT NULL.
ALTER TABLE law_versions ADD COLUMN IF NOT EXISTS page_hash text;
ALTER TABLE law_versions ADD COLUMN IF NOT EXISTS cache_path text;
DELETE FROM law_versions WHERE cache_path IS NULL;
ALTER TABLE law_versions ALTER COLUMN cache_path SET NOT NULL;
ALTER TABLE law_versions ALTER COLUMN page_hash SET NOT NULL;
ALTER TABLE law_versions DROP COLUMN IF EXISTS kind;
ALTER TABLE law_versions DROP COLUMN IF EXISTS text_blob_id;

COMMIT;
