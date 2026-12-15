BEGIN;

ALTER TABLE laws DROP CONSTRAINT IF EXISTS laws_form_of_government_check;
ALTER TABLE laws DROP COLUMN IF EXISTS form_of_government;

COMMIT;
