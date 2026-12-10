-- Each jurisdiction's current outcome per pipeline, so /issues/pipeline reads one row per pair instead of
-- working out the latest run from the whole run history on every request. Derived: database/pipeline_outcome_refresh.py
-- writes it beside every run and issue write; one_offs/05_rebuild_pipeline_outcomes.py recreates it from pipeline_runs.
-- Created empty: run the rebuild once after this deploy.

BEGIN;

CREATE TABLE IF NOT EXISTS pipeline_outcomes (
    jurisdiction_ocdid  text        NOT NULL,
    kind                text        NOT NULL,
    outcome             text        NOT NULL CHECK (outcome IN ('failed', 'warning', 'not_run', 'ok')),
    latest_run_id       uuid        REFERENCES pipeline_runs (id) ON DELETE CASCADE,
    latest_status       text,
    latest_finished_at  timestamptz,
    issue_types         text[]      NOT NULL DEFAULT '{}',
    running_run_id      uuid        REFERENCES pipeline_runs (id) ON DELETE CASCADE,
    running_step        text,
    running_updated_at  timestamptz,
    PRIMARY KEY (jurisdiction_ocdid, kind)
);

-- The cascades look rows up by these; unindexed, deleting runs scans this table once per run.
CREATE INDEX IF NOT EXISTS pipeline_outcomes_latest_run_id_idx ON pipeline_outcomes (latest_run_id);
CREATE INDEX IF NOT EXISTS pipeline_outcomes_running_run_id_idx ON pipeline_outcomes (running_run_id);

COMMIT;
