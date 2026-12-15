BEGIN;

-- A part's mark from its statute's zip manifest: whether it holds the law on local government's form.
ALTER TABLE laws ADD COLUMN IF NOT EXISTS form_of_government boolean;
ALTER TABLE laws DROP CONSTRAINT IF EXISTS laws_form_of_government_check;
ALTER TABLE laws ADD CONSTRAINT laws_form_of_government_check CHECK (form_of_government IS NULL OR part_of_law_id IS NOT NULL);

COMMIT;
