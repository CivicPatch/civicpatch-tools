-- A jurisdiction's law sources (shared.schemas.LawSource): its constitution, statutes, charter, code library and
-- chosen forms. Changed one row at a time through /api/v1/jurisdictions/{ocdid}/law_sources; read by pipeline 1.
-- kind is not checked here: the model's closed set is the one list, and a new kind needs no migration.
-- A row's source is a list (listed_by_url finds a list's rows again) or the person who added it, never both; edits keep it.

BEGIN;

CREATE TABLE IF NOT EXISTS law_sources (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    jurisdiction_ocdid text NOT NULL REFERENCES jurisdictions(jurisdiction_ocdid),
    kind               text NOT NULL,
    url                text CHECK (url <> ''),
    listed_by          text CHECK (listed_by <> ''),
    listed_by_url      text CHECK (listed_by_url <> ''),
    as_of              date,
    added_by_user_id   uuid REFERENCES users(id),
    created_at         timestamptz NOT NULL DEFAULT now(),
    UNIQUE (jurisdiction_ocdid, kind, url),
    CHECK (num_nonnulls(listed_by_url, added_by_user_id) = 1),
    CHECK ((listed_by IS NULL) = (listed_by_url IS NULL))
);

-- One row per place per list: saving a list finds its rows by it.
CREATE UNIQUE INDEX IF NOT EXISTS law_sources_listed_by_url ON law_sources (jurisdiction_ocdid, listed_by_url)
    WHERE listed_by_url IS NOT NULL;

COMMIT;
