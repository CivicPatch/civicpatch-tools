-- Replaces law_uploads and law_upload_links, never deployed, so nothing is carried over.
-- Removing a document deletes its rows; the change is recorded on the jurisdiction.

BEGIN;

DROP TABLE IF EXISTS law_upload_links;
DROP TABLE IF EXISTS law_uploads;

CREATE TABLE IF NOT EXISTS jurisdiction_documents (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    jurisdiction_ocdid text NOT NULL REFERENCES jurisdictions(jurisdiction_ocdid),
    file_blob_id       uuid NOT NULL REFERENCES blobs(id),
    title              text NOT NULL CHECK (title <> ''),
    kind               text NOT NULL CHECK (kind IN (
        'constitution', 'statute', 'charter', 'code', 'optional_plan', 'ballot_measure', 'roster', 'minutes', 'letter'
    )),
    obtained_how       text NOT NULL CHECK (obtained_how IN ('downloaded', 'emailed', 'mailed')),
    copy_of_url        text CHECK (copy_of_url <> ''),
    publisher          text CHECK (publisher <> ''),
    obtained_from      text CHECK (obtained_from <> ''),
    document_date      date,
    current_through    date,
    received_on        date,
    note               text CHECK (note <> ''),
    added_by_user_id   uuid NOT NULL REFERENCES users(id),
    created_at         timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS jurisdiction_documents_jurisdiction_ocdid_idx
    ON jurisdiction_documents (jurisdiction_ocdid, created_at DESC);
CREATE INDEX IF NOT EXISTS jurisdiction_documents_copy_of_url_idx
    ON jurisdiction_documents (copy_of_url, created_at DESC) WHERE copy_of_url IS NOT NULL;

CREATE TABLE IF NOT EXISTS document_tags (
    document_id      uuid NOT NULL REFERENCES jurisdiction_documents(id) ON DELETE CASCADE,
    tag              text NOT NULL CHECK (tag IN ('scanned', 'partial', 'certified_copy', 'draft')),
    added_by_user_id uuid NOT NULL REFERENCES users(id),
    created_at       timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (document_id, tag)
);

-- A document that is a law's text. law_url is the law's url when linked: a url saved since leaves the document behind.
CREATE TABLE IF NOT EXISTS law_documents (
    law_id            uuid NOT NULL REFERENCES laws(id) ON DELETE CASCADE,
    document_id       uuid NOT NULL REFERENCES jurisdiction_documents(id) ON DELETE CASCADE,
    law_url           text NOT NULL CHECK (law_url <> ''),
    linked_by_user_id uuid NOT NULL REFERENCES users(id),
    created_at        timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (law_id, document_id)
);
CREATE INDEX IF NOT EXISTS law_documents_document_id_idx ON law_documents (document_id);

-- A maintainer's one-time link for sending one document's file, handed to their chat. Using it deletes the row;
-- the token is kept only as its hash (`lib/hash.py`). description: what the file is, as `DocumentDescription`.
CREATE TABLE IF NOT EXISTS upload_links (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    jurisdiction_ocdid text NOT NULL REFERENCES jurisdictions(jurisdiction_ocdid),
    description        jsonb NOT NULL,
    token_hash         text NOT NULL CHECK (token_hash <> ''),
    created_by_user_id uuid NOT NULL REFERENCES users(id),
    created_at         timestamptz NOT NULL DEFAULT now(),
    expires_at         timestamptz NOT NULL CHECK (expires_at > created_at)
);

COMMIT;
