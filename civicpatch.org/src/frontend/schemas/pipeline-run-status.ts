// Mirrors PipelineRunStatus in shared/utils/statuses.py. A run mid-pipeline stores its step name
// instead, so a status read from a run is a string, not only one of these.
export const PipelineRunStatus = {
  PENDING: "PENDING",
  RUNNING: "RUNNING",
  INIT: "INIT",
  SEND_ERROR: "SEND_ERROR",
  SUCCESS: "SUCCESS",
  ERROR: "ERROR",
  RESOLVED: "RESOLVED",
  CANCELLED: "CANCELLED",
} as const;
