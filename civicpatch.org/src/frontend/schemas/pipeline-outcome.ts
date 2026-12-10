// Mirrors PipelineOutcome in schemas/jurisdiction_pipelines.py: how a pipeline's latest finished run went. Worst first.
export const PipelineOutcome = {
  FAILED: "failed",
  WARNING: "warning",
  NOT_RUN: "not_run",
  OK: "ok",
} as const;

export type PipelineOutcome = (typeof PipelineOutcome)[keyof typeof PipelineOutcome];

export const PIPELINE_OUTCOMES: PipelineOutcome[] = [
  PipelineOutcome.FAILED,
  PipelineOutcome.WARNING,
  PipelineOutcome.NOT_RUN,
  PipelineOutcome.OK,
];

export const OUTCOME_LABELS: Record<PipelineOutcome, string> = {
  [PipelineOutcome.FAILED]: "failed",
  [PipelineOutcome.WARNING]: "warning",
  [PipelineOutcome.NOT_RUN]: "not run",
  [PipelineOutcome.OK]: "ok",
};
