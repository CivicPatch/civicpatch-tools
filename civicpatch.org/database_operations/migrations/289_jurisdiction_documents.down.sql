BEGIN;

DROP TABLE IF EXISTS upload_links;
DROP TABLE IF EXISTS law_documents;
DROP TABLE IF EXISTS document_tags;
DROP TABLE IF EXISTS jurisdiction_documents;

CREATE TABLE IF NOT EXISTS law_uploads (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    law_id              uuid NOT NULL REFERENCES laws(id) ON DELETE CASCADE,
    url                 text NOT NULL CHECK (url <> ''),
    file_blob_id        uuid NOT NULL REFERENCES blobs(id),
    uploaded_by_user_id uuid NOT NULL REFERENCES users(id),
    created_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS law_uploads_law_id_created_at_idx ON law_uploads (law_id, created_at DESC);

CREATE TABLE IF NOT EXISTS law_upload_links (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    law_id             uuid NOT NULL REFERENCES laws(id) ON DELETE CASCADE,
    token_hash         text NOT NULL CHECK (token_hash <> ''),
    created_by_user_id uuid NOT NULL REFERENCES users(id),
    created_at         timestamptz NOT NULL DEFAULT now(),
    expires_at         timestamptz NOT NULL CHECK (expires_at > created_at)
);

COMMIT;
