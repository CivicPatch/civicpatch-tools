-- A law version is one distinct text of a law: a re-read of the same text moves last_checked_at, a changed text adds a row.
-- Rows are deleted, not migrated (they have no law); pipeline 1 collects them again, so the governing law that cites them is cleared too.

BEGIN;

DELETE FROM law_versions;
UPDATE jurisdictions SET extras_governing_law = NULL WHERE extras_governing_law IS NOT NULL;

-- A view some databases kept from before 277, which no migration made, reads the dropped columns.
DROP VIEW IF EXISTS governing_law_source_pages;
DROP INDEX IF EXISTS law_versions_jurisdiction_ocdid_idx;
ALTER TABLE law_versions DROP COLUMN IF EXISTS jurisdiction_ocdid;
ALTER TABLE law_versions DROP COLUMN IF EXISTS kind;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'law_versions' AND column_name = 'collected_at') THEN
        ALTER TABLE law_versions RENAME COLUMN collected_at TO first_seen_at;
    END IF;
END $$;

ALTER TABLE law_versions ADD COLUMN IF NOT EXISTS law_id uuid NOT NULL REFERENCES laws (id) ON DELETE CASCADE;
ALTER TABLE law_versions ADD COLUMN IF NOT EXISTS last_checked_at timestamptz NOT NULL DEFAULT now();
ALTER TABLE law_versions ADD COLUMN IF NOT EXISTS pipeline_run_id uuid REFERENCES pipeline_runs (id);
ALTER TABLE law_versions ADD COLUMN IF NOT EXISTS uploaded_by_user_id uuid REFERENCES users (id);

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'law_versions_source_check' AND conrelid = 'law_versions'::regclass) THEN
        ALTER TABLE law_versions ADD CONSTRAINT law_versions_source_check CHECK (num_nonnulls(pipeline_run_id, uploaded_by_user_id) = 1);
    END IF;
END $$;

CREATE UNIQUE INDEX IF NOT EXISTS law_versions_law_id_text_blob_id ON law_versions (law_id, text_blob_id);

COMMIT;
