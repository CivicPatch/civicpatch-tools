// The marks every outcome view shares: an outcome's glyph, a cell's one line, a run's progress line.

import { html, nothing } from "lit-html";
import { OUTCOME_LABELS, PipelineOutcome } from "../../../schemas/pipeline-outcome.js";
import { durationBetween } from "../../../utils/date-utils.js";
import { formatDay, utcDay } from "../../../utils/day-format.js";
import { formatIssueType } from "../utils.js";
import { cellSummary, isRunning, type PipelineCell } from "./outcomes-model.js";

// Shape and colour both carry the outcome, so neither is needed alone.
const GLYPH: Record<PipelineOutcome, string> = {
  [PipelineOutcome.FAILED]: "fa-solid fa-xmark",
  [PipelineOutcome.WARNING]: "fa-solid fa-exclamation",
  [PipelineOutcome.NOT_RUN]: "fa-solid fa-minus",
  [PipelineOutcome.OK]: "fa-solid fa-check",
};

export const RUNNING_GLYPH = html`<i class="fa-solid fa-ellipsis" aria-hidden="true"></i>`;

export function outcomeGlyph(outcome: PipelineOutcome) {
  return html`<span class="outcome-glyph outcome-glyph--${outcome}" role="img" aria-label=${OUTCOME_LABELS[outcome]}
    ><i class=${GLYPH[outcome]} aria-hidden="true"></i
  ></span>`;
}

export function finishedDay(iso: string): string {
  return formatDay(utcDay(new Date(iso)));
}

export function stepName(step: string): string {
  return step.toLowerCase();
}

export function runLine(cell: PipelineCell, now: Date) {
  if (!isRunning(cell)) return nothing;
  const progress = cell.progress ?? 0;
  const elapsed = cell.started_at ? durationBetween(cell.started_at, now.toISOString()) : "";
  return html`<span class="outcome-run">
    ${RUNNING_GLYPH}
    <span class="outcome-run__bar" role="img" aria-label="${progress}% done"><i style="width:${progress}%"></i></span>
    <span>${progress}% ${stepName(cell.status ?? "")}, ${elapsed}</span>
  </span>`;
}

function issueName(label: string, older: boolean): string {
  return older ? `${label} (older)` : label;
}

// The heaviest issue by name and how many more, else when the latest run finished.
export function cellLine(cell: PipelineCell) {
  const summary = cellSummary(cell);
  if (summary) {
    return html`<span class="outcome-line__name">${issueName(summary.name, summary.older)}</span>${summary.more
        ? html`<span class="outcome-line__more">+${summary.more}</span>`
        : nothing}`;
  }
  if (cell.latest_finished_at) return html`<span class="outcome-line__date">${finishedDay(cell.latest_finished_at)}</span>`;
  return html`<span class="outcome-line__date">${OUTCOME_LABELS[cell.outcome]}</span>`;
}

export function cellTitle(cell: PipelineCell): string {
  const names: string[] = [];
  for (const issue of cell.issues) {
    names.push(issueName(formatIssueType(issue.issue_type), !issue.from_latest_run));
  }
  return names.join(", ");
}
