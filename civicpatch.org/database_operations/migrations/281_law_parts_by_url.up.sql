-- A law's parts are saved by the run that reads them: one row per url under its law, so a rerun finds the same row.

BEGIN;

CREATE UNIQUE INDEX IF NOT EXISTS laws_part_of_law_id_url ON laws (part_of_law_id, url) WHERE part_of_law_id IS NOT NULL;

COMMIT;
