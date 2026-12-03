// Mirrors PipelineStage in schemas/jurisdiction_pipelines.py: where one pipeline stands for one jurisdiction.
export const PipelineStage = {
  RUNNING: "running",
  DONE: "done",
  WAITING: "waiting",
  NOT_RUN: "not_run",
} as const;

export type PipelineStage = (typeof PipelineStage)[keyof typeof PipelineStage];
