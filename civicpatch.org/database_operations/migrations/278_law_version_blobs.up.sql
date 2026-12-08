-- A law version's text is a blob, and the version says which kind of law it is.
-- Rows from before blobs are deleted, not copied: pipeline 1 fetches their texts again.

BEGIN;

ALTER TABLE law_versions ADD COLUMN IF NOT EXISTS text_blob_id uuid REFERENCES blobs (id);
ALTER TABLE law_versions ADD COLUMN IF NOT EXISTS kind text;
DELETE FROM law_versions WHERE text_blob_id IS NULL OR kind IS NULL;
ALTER TABLE law_versions ALTER COLUMN text_blob_id SET NOT NULL;
ALTER TABLE law_versions ALTER COLUMN kind SET NOT NULL;
ALTER TABLE law_versions DROP COLUMN IF EXISTS page_hash;
ALTER TABLE law_versions DROP COLUMN IF EXISTS cache_path;

-- Pipeline 2 reads every listed id, so ids of deleted rows come off the list.
UPDATE jurisdictions
SET extras_governing_law = jsonb_set(
    extras_governing_law,
    '{law_version_ids}',
    coalesce(
        (
            SELECT jsonb_agg(listed.id)
            FROM jsonb_array_elements_text(extras_governing_law -> 'law_version_ids') AS listed (id)
            WHERE listed.id IN (SELECT law_versions.id::text FROM law_versions)
        ),
        '[]'::jsonb
    )
)
WHERE extras_governing_law ? 'law_version_ids';

COMMIT;
