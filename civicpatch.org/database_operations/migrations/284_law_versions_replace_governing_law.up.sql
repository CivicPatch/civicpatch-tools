-- Pipeline 2 reads the laws' versions, so extras_governing_law goes; a government form keeps who set it.

BEGIN;

ALTER TABLE jurisdictions ADD COLUMN IF NOT EXISTS extras_government_form_source jsonb;

-- A form saved before this has a source only where the activity log names the person who set it to its
-- present value; any other is kept with none, and a run may replace it.
UPDATE jurisdictions j
SET extras_government_form_source = jsonb_build_object('user_id', set_by.user_id::text)
FROM (
    SELECT DISTINCT ON (a.jurisdiction_ocdid) a.jurisdiction_ocdid, a.user_id, change ->> 'after' AS form
    FROM activity a, jsonb_array_elements(a.changes -> 'fields') change
    WHERE change ->> 'field' = 'government_form'
    ORDER BY a.jurisdiction_ocdid, a.created_at DESC
) set_by
WHERE set_by.jurisdiction_ocdid = j.jurisdiction_ocdid
  AND set_by.user_id IS NOT NULL
  AND set_by.form = j.extras_government_form;

ALTER TABLE jurisdictions ADD CONSTRAINT jurisdictions_government_form_source_has_form
    CHECK (extras_government_form_source IS NULL OR extras_government_form IS NOT NULL);

UPDATE jurisdictions
SET extras_organizations = jsonb_set(
    extras_organizations #- '{extras,governing_law_collected_at}',
    '{extras,newest_law_version_seen_at}',
    extras_organizations -> 'extras' -> 'governing_law_collected_at'
)
WHERE extras_organizations -> 'extras' ? 'governing_law_collected_at';

ALTER TABLE jurisdictions DROP COLUMN IF EXISTS extras_governing_law;

COMMIT;
