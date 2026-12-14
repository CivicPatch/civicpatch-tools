BEGIN;

-- A kind of law every place of a state with that legal status word (city, town) must have, and the law that says so.
CREATE TABLE IF NOT EXISTS required_laws (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    state text NOT NULL,
    lsad text NOT NULL,
    kind text NOT NULL,
    citation text NOT NULL,
    added_by_user_id uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT required_laws_rule_unique UNIQUE (state, lsad, kind)
);

COMMIT;
