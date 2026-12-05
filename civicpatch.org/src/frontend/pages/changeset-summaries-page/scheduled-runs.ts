// The days each state's pipeline schedules fire in a month (GET /api/v1/pipeline_settings/scheduled_runs).
// The month grid marks each on its day, as it does elections.

import type { PipelineKind } from "../../schemas/pipeline-kinds.js";

export interface ScheduledRun {
  state: string;
  kind: PipelineKind;
  day: string;
}
