-- The law versions each pipeline 1 run read: pipeline 2 reads the place's latest run's, so a part dropped from a
-- table of contents is no longer read.

BEGIN;

CREATE TABLE IF NOT EXISTS pipeline_run_law_versions (
    pipeline_run_id uuid NOT NULL REFERENCES pipeline_runs(id) ON DELETE CASCADE,
    law_version_id  uuid NOT NULL REFERENCES law_versions(id) ON DELETE CASCADE,
    PRIMARY KEY (pipeline_run_id, law_version_id)
);
CREATE INDEX IF NOT EXISTS pipeline_run_law_versions_law_version_id_idx ON pipeline_run_law_versions (law_version_id);

-- What pipeline 2 read before this: the newest version of each of the place's and its state's laws and parts,
-- leaving out a table of contents with parts, as read by the place's latest successful pipeline 1 run (a place's
-- run reads its state's statutes too). Only into an empty table, so a rerun adds no version to a run that did
-- not read it.
INSERT INTO pipeline_run_law_versions (pipeline_run_id, law_version_id)
SELECT latest.id, newest.id
FROM (
    SELECT DISTINCT ON (pipeline_runs.jurisdiction_ocdid) pipeline_runs.id, pipeline_runs.jurisdiction_ocdid
    FROM pipeline_runs
    WHERE pipeline_runs.kind = 'governing_law_collector' AND pipeline_runs.status = 'SUCCESS'
    ORDER BY pipeline_runs.jurisdiction_ocdid, pipeline_runs.created_at DESC
) latest
JOIN jurisdictions place ON place.jurisdiction_ocdid = latest.jurisdiction_ocdid
JOIN LATERAL (
    SELECT DISTINCT ON (law_versions.law_id) law_versions.id
    FROM law_versions JOIN laws ON laws.id = law_versions.law_id
    WHERE (laws.jurisdiction_ocdid = place.jurisdiction_ocdid
           OR laws.jurisdiction_ocdid IN (SELECT s.jurisdiction_ocdid FROM jurisdictions s WHERE s.state = place.state AND s.level = 'state'))
      AND NOT EXISTS (SELECT 1 FROM laws part WHERE part.part_of_law_id = laws.id)
    ORDER BY law_versions.law_id, law_versions.first_seen_at DESC
) newest ON true
WHERE NOT EXISTS (SELECT 1 FROM pipeline_run_law_versions)
ON CONFLICT DO NOTHING;

COMMIT;
