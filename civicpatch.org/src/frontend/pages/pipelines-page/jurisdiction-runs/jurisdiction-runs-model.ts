// What a jurisdiction's three pipeline cells say, and which rows a pipeline pick keeps. Pure.

import { PIPELINE_LABELS, type PipelineKind } from "../../../schemas/pipeline-kinds.js";
import { PipelineStage } from "../../../schemas/pipeline-stage.js";
import { durationBetween } from "../../../utils/date-utils.js";

// Mirrors JurisdictionPipelines and PipelineCell in schemas/jurisdiction_pipelines.py.
export interface PipelineCell {
  kind: PipelineKind;
  stage: PipelineStage;
  pipeline_run_id: string | null;
  status: string | null;
  progress: number | null;
  started_at: string | null;
  last_done_at: string | null;
}

export interface JurisdictionPipelines {
  jurisdiction_ocdid: string;
  jurisdiction_name: string;
  state: string;
  cells: PipelineCell[];
}

export const STAGE_WORD: Record<PipelineStage, string> = {
  [PipelineStage.RUNNING]: "running",
  [PipelineStage.DONE]: "done",
  [PipelineStage.WAITING]: "waits",
  [PipelineStage.NOT_RUN]: "not run",
};

export function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

// The nearest earlier pipeline that is running: the one this cell waits on.
export function waitsOn(cells: PipelineCell[], index: number): PipelineKind | null {
  for (let earlier = index - 1; earlier >= 0; earlier -= 1) {
    if (cells[earlier].stage === PipelineStage.RUNNING) return cells[earlier].kind;
  }
  return null;
}

export function cellDetail(cells: PipelineCell[], index: number, now: Date): string {
  const cell = cells[index];
  if (cell.stage === PipelineStage.RUNNING) {
    const elapsed = cell.started_at ? durationBetween(cell.started_at, now.toISOString()) : "";
    return `${cell.progress ?? 0}%, ${elapsed}`;
  }
  if (cell.stage === PipelineStage.WAITING) {
    const on = waitsOn(cells, index);
    return on ? `on ${PIPELINE_LABELS[on].toLowerCase()}` : "";
  }
  if (cell.stage === PipelineStage.DONE && cell.last_done_at) return shortDate(cell.last_done_at);
  return "";
}

// No pick keeps every row; a pick keeps the rows where that pipeline is running.
export function rowsFor(rows: JurisdictionPipelines[], picked: PipelineKind | null): JurisdictionPipelines[] {
  if (picked === null) return rows;
  return rows.filter((row) =>
    row.cells.some((cell) => cell.kind === picked && cell.stage === PipelineStage.RUNNING),
  );
}
