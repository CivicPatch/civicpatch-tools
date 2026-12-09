BEGIN;

ALTER TABLE law_versions DROP COLUMN IF EXISTS file_blob_id;

COMMIT;
