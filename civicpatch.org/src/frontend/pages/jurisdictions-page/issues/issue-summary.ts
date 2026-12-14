import { PIPELINE_OUTCOMES, PipelineOutcome } from "../../../schemas/pipeline-outcome.js";
import type { PipelineCell } from "../../issues-page/outcomes/outcomes-model.js";

export interface IssueSummary {
  outcome: PipelineOutcome;
  pipelineCount: number;
  reportCount: number;
}

// Constraint: by_jurisdiction lists active places only, so an inactive one comes back with no row.
export function placeCells(rows: { cells: PipelineCell[] }[]): PipelineCell[] {
  return rows.length ? rows[0].cells : [];
}

export function worstOutcome(cells: PipelineCell[]): PipelineOutcome {
  const found = PIPELINE_OUTCOMES.find((outcome) => cells.some((cell) => cell.outcome === outcome));
  return found ?? PipelineOutcome.NOT_RUN;
}

export function countIssues(countsByType: Record<string, number>): number {
  return Object.values(countsByType).reduce((total, count) => total + count, 0);
}

export function summaryLine(summary: IssueSummary): string {
  const open = summary.pipelineCount + summary.reportCount;
  if (!open) return "no open issues";
  return `${open} open: ${summary.pipelineCount} pipeline, ${summary.reportCount} reported`;
}
