-- Every file civicpatch.org stores: one row per object, keyed by its content. A table that needs a file points at it
-- by blob_id and keeps the place, kind and author on its own row: one object can serve many rows.

BEGIN;

CREATE TABLE IF NOT EXISTS blobs (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    bucket       text NOT NULL CHECK (bucket <> ''),
    key          text NOT NULL CHECK (key <> ''),
    sha256       text NOT NULL CHECK (sha256 <> ''),
    content_type text NOT NULL CHECK (content_type <> ''),
    size_bytes   bigint NOT NULL CHECK (size_bytes >= 0),
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (bucket, key)
);

COMMIT;
