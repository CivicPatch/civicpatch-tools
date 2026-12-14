import type { PipelineKind } from "../../../schemas/pipeline-kinds.js";
import type { PipelineOutcome } from "../../../schemas/pipeline-outcome.js";
import { formatDay, utcDay } from "../../../utils/day-format.js";
import { isRunning, type PipelineCell } from "../../issues-page/outcomes/outcomes-model.js";
import { REPORTED, type IssueGroup, type IssueGroupKey } from "./group-issues.js";

export interface PipelineStep {
  key: PipelineKind;
  outcome: PipelineOutcome;
  lastRun: string;
  count: number;
}

export interface ReportedStep {
  key: typeof REPORTED;
  count: number;
}

export type StepCell = PipelineStep | ReportedStep;

function lastRun(cell: PipelineCell): string {
  if (isRunning(cell)) return "running";
  if (cell.latest_finished_at) return `last run ${formatDay(utcDay(new Date(cell.latest_finished_at)))}`;
  return "not run";
}

function countOf(groups: IssueGroup[], key: IssueGroupKey): number {
  return groups.find((group) => group.key === key)?.total ?? 0;
}

export function stepCells(cells: PipelineCell[], groups: IssueGroup[]): StepCell[] {
  const pipelines: StepCell[] = cells.map((cell) => ({
    key: cell.kind,
    outcome: cell.outcome,
    lastRun: lastRun(cell),
    count: countOf(groups, cell.kind),
  }));
  return [...pipelines, { key: REPORTED, count: countOf(groups, REPORTED) }];
}
