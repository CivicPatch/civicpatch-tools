-- The outcome and in-flight reads take each pipeline's newest run per jurisdiction (DISTINCT ON
-- jurisdiction_ocdid, kind ORDER BY created_at DESC); this index serves that order.

BEGIN;

CREATE INDEX IF NOT EXISTS pipeline_runs_jurisdiction_kind_created_at_idx
    ON pipeline_runs (jurisdiction_ocdid, kind, created_at DESC);

COMMIT;
