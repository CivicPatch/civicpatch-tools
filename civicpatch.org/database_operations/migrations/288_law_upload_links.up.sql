-- A maintainer's one-time link for sending one law's file, handed to their chat. Using a link deletes its row, so
-- it works once; the token is kept only as its hash (`lib/hash.py`).

BEGIN;

CREATE TABLE IF NOT EXISTS law_upload_links (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    law_id             uuid NOT NULL REFERENCES laws(id) ON DELETE CASCADE,
    token_hash         text NOT NULL CHECK (token_hash <> ''),
    created_by_user_id uuid NOT NULL REFERENCES users(id),
    created_at         timestamptz NOT NULL DEFAULT now(),
    expires_at         timestamptz NOT NULL CHECK (expires_at > created_at)
);

COMMIT;
