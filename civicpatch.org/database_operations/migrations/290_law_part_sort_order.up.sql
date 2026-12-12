BEGIN;

-- A part's place in its law's table of contents; a run sets it each time it reads the part.
ALTER TABLE laws ADD COLUMN IF NOT EXISTS sort_order integer;
ALTER TABLE laws DROP CONSTRAINT IF EXISTS laws_sort_order_check;
ALTER TABLE laws ADD CONSTRAINT laws_sort_order_check CHECK (sort_order IS NULL OR (sort_order >= 1 AND part_of_law_id IS NOT NULL));

COMMIT;
