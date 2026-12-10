BEGIN;

-- What pipeline 1 wrote is gone: the next pipeline 1 run writes it again.
ALTER TABLE jurisdictions ADD COLUMN IF NOT EXISTS extras_governing_law jsonb;

UPDATE jurisdictions
SET extras_organizations = jsonb_set(
    extras_organizations #- '{extras,newest_law_version_seen_at}',
    '{extras,governing_law_collected_at}',
    extras_organizations -> 'extras' -> 'newest_law_version_seen_at'
)
WHERE extras_organizations -> 'extras' ? 'newest_law_version_seen_at';

ALTER TABLE jurisdictions DROP CONSTRAINT IF EXISTS jurisdictions_government_form_source_has_form;
ALTER TABLE jurisdictions DROP COLUMN IF EXISTS extras_government_form_source;

COMMIT;
