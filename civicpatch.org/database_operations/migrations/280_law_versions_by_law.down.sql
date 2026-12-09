-- Versions go: the old table had no law to hang them on.

BEGIN;

DELETE FROM law_versions;

DROP INDEX IF EXISTS law_versions_law_id_text_blob_id;
ALTER TABLE law_versions DROP CONSTRAINT IF EXISTS law_versions_source_check;
ALTER TABLE law_versions DROP COLUMN IF EXISTS uploaded_by_user_id;
ALTER TABLE law_versions DROP COLUMN IF EXISTS pipeline_run_id;
ALTER TABLE law_versions DROP COLUMN IF EXISTS last_checked_at;
ALTER TABLE law_versions DROP COLUMN IF EXISTS law_id;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'law_versions' AND column_name = 'first_seen_at') THEN
        ALTER TABLE law_versions RENAME COLUMN first_seen_at TO collected_at;
    END IF;
END $$;

ALTER TABLE law_versions ADD COLUMN IF NOT EXISTS jurisdiction_ocdid text NOT NULL REFERENCES jurisdictions (jurisdiction_ocdid);
ALTER TABLE law_versions ADD COLUMN IF NOT EXISTS kind text NOT NULL;
CREATE INDEX IF NOT EXISTS law_versions_jurisdiction_ocdid_idx ON law_versions (jurisdiction_ocdid);

COMMIT;
