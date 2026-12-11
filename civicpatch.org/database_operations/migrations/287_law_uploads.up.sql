-- A file a person uploaded for a law pipeline 1 could not download. Append-only: a run reads the law's newest
-- upload made for its current url; a person removing the file deletes the law's rows.

BEGIN;

CREATE TABLE IF NOT EXISTS law_uploads (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    law_id              uuid NOT NULL REFERENCES laws(id) ON DELETE CASCADE,
    url                 text NOT NULL CHECK (url <> ''),
    file_blob_id        uuid NOT NULL REFERENCES blobs(id),
    uploaded_by_user_id uuid NOT NULL REFERENCES users(id),
    created_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS law_uploads_law_id_created_at_idx ON law_uploads (law_id, created_at DESC);

COMMIT;
