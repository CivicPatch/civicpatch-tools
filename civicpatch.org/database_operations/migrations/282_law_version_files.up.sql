-- A law version keeps the file it was read from beside its markdown; versions stored before this have none.

BEGIN;

ALTER TABLE law_versions ADD COLUMN IF NOT EXISTS file_blob_id uuid REFERENCES blobs (id);

COMMIT;
