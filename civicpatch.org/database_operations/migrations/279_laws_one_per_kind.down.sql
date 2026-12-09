-- The deleted list rows don't come back; parts and run-found laws go, since the old table had no room for them.

BEGIN;

UPDATE activity
SET changes = replace(replace(changes::text, '"kind": "ballot_measure"', '"kind": "ballot_choice"'), '"kind": "optional_plan"', '"kind": "chosen_form"')::jsonb
WHERE changes @> '{"fields": [{"field": "law"}]}';

UPDATE pipeline_run_issues
SET data = replace(replace(data::text, '"kind": "ballot_measure"', '"kind": "ballot_choice"'), '"kind": "optional_plan"', '"kind": "chosen_form"')::jsonb
WHERE data ? 'laws';

UPDATE law_versions SET kind = 'ballot_choice' WHERE kind = 'ballot_measure';
UPDATE law_versions SET kind = 'chosen_form' WHERE kind = 'optional_plan';
UPDATE laws SET kind = 'ballot_choice' WHERE kind = 'ballot_measure';
UPDATE laws SET kind = 'chosen_form' WHERE kind = 'optional_plan';

DELETE FROM laws WHERE part_of_law_id IS NOT NULL OR pipeline_run_id IS NOT NULL;

DROP INDEX IF EXISTS laws_jurisdiction_ocdid_kind;
ALTER TABLE laws DROP CONSTRAINT IF EXISTS laws_source_check;

ALTER TABLE laws DROP COLUMN IF EXISTS pipeline_run_id;
ALTER TABLE laws DROP COLUMN IF EXISTS part_of_law_id;
ALTER TABLE laws DROP COLUMN IF EXISTS source_url;
ALTER TABLE laws DROP COLUMN IF EXISTS citation;
ALTER TABLE laws DROP COLUMN IF EXISTS name;
ALTER TABLE laws ALTER COLUMN url DROP NOT NULL;

ALTER TABLE laws ADD COLUMN IF NOT EXISTS listed_by text CHECK (listed_by <> '');
ALTER TABLE laws ADD COLUMN IF NOT EXISTS listed_by_url text CHECK (listed_by_url <> '');
ALTER TABLE laws ADD COLUMN IF NOT EXISTS as_of date;
ALTER TABLE laws ADD CONSTRAINT laws_check CHECK (num_nonnulls(listed_by_url, added_by_user_id) = 1);
ALTER TABLE laws ADD CONSTRAINT laws_check1 CHECK ((listed_by IS NULL) = (listed_by_url IS NULL));
ALTER TABLE laws ADD CONSTRAINT laws_jurisdiction_ocdid_kind_url_key UNIQUE (jurisdiction_ocdid, kind, url);
CREATE UNIQUE INDEX IF NOT EXISTS laws_listed_by_url ON laws (jurisdiction_ocdid, listed_by_url) WHERE listed_by_url IS NOT NULL;

COMMIT;
