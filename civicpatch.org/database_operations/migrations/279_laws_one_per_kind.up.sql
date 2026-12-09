-- A law is the table of contents a person or a run cites: one per kind per place, its parts beside it.
-- List rows are deleted, not kept: a list is neither a person nor a run, and the chat saves each place's law again.
-- Constraints are guarded as in 222.

BEGIN;

DELETE FROM laws WHERE listed_by_url IS NOT NULL OR url IS NULL;

DO $$
DECLARE
    old_name text;
BEGIN
    FOREACH old_name IN ARRAY ARRAY[
        'laws_check',
        'laws_check1',
        'laws_listed_by_check',
        'laws_listed_by_url_check',
        'laws_jurisdiction_ocdid_kind_url_key'
    ]
    LOOP
        IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = old_name AND conrelid = 'laws'::regclass) THEN
            EXECUTE format('ALTER TABLE laws DROP CONSTRAINT %I', old_name);
        END IF;
    END LOOP;
END $$;

DROP INDEX IF EXISTS laws_listed_by_url;

ALTER TABLE laws DROP COLUMN IF EXISTS listed_by;
ALTER TABLE laws DROP COLUMN IF EXISTS listed_by_url;
ALTER TABLE laws DROP COLUMN IF EXISTS as_of;

ALTER TABLE laws ALTER COLUMN url SET NOT NULL;
ALTER TABLE laws ADD COLUMN IF NOT EXISTS name text CHECK (name <> '');
ALTER TABLE laws ADD COLUMN IF NOT EXISTS citation text CHECK (citation <> '');
ALTER TABLE laws ADD COLUMN IF NOT EXISTS source_url text CHECK (source_url <> '');
ALTER TABLE laws ADD COLUMN IF NOT EXISTS part_of_law_id uuid REFERENCES laws (id) ON DELETE CASCADE;
ALTER TABLE laws ADD COLUMN IF NOT EXISTS pipeline_run_id uuid REFERENCES pipeline_runs (id);

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'laws_source_check' AND conrelid = 'laws'::regclass) THEN
        ALTER TABLE laws ADD CONSTRAINT laws_source_check CHECK (num_nonnulls(added_by_user_id, pipeline_run_id) = 1);
    END IF;
END $$;

-- Parts share their law's kind, so only a law that is not a part is one per kind.
CREATE UNIQUE INDEX IF NOT EXISTS laws_jurisdiction_ocdid_kind ON laws (jurisdiction_ocdid, kind) WHERE part_of_law_id IS NULL;

UPDATE laws SET kind = 'ballot_measure' WHERE kind = 'ballot_choice';
UPDATE laws SET kind = 'optional_plan' WHERE kind = 'chosen_form';
UPDATE law_versions SET kind = 'ballot_measure' WHERE kind = 'ballot_choice';
UPDATE law_versions SET kind = 'optional_plan' WHERE kind = 'chosen_form';

-- The old values also sit in a miss issue's `laws` and an activity row's `law` field; the leading key keeps it exact.
UPDATE pipeline_run_issues
SET data = replace(replace(data::text, '"kind": "ballot_choice"', '"kind": "ballot_measure"'), '"kind": "chosen_form"', '"kind": "optional_plan"')::jsonb
WHERE data ? 'laws';

UPDATE activity
SET changes = replace(replace(changes::text, '"kind": "ballot_choice"', '"kind": "ballot_measure"'), '"kind": "chosen_form"', '"kind": "optional_plan"')::jsonb
WHERE changes @> '{"fields": [{"field": "law"}]}';

COMMIT;
