// One jurisdiction's pipelines in order: each one's latest run, its issues by level, and cancel for a running one.

import { html, nothing } from "lit-html";
import { PIPELINE_LABELS } from "../../../schemas/pipeline-kinds.js";
import { finishedDay, outcomeGlyph, runLine } from "./outcome-cell.js";
import { formatIssueType } from "../utils.js";
import { isRunning, splitIssues, type CellIssue, type JurisdictionPipelines, type PipelineCell } from "./outcomes-model.js";

function issueList(heading: string, issues: CellIssue[]) {
  if (!issues.length) return nothing;
  return html`<div class="outcome-panel__level">
    <h4 class="outcome-panel__level-title">${heading}</h4>
    <ul class="outcome-panel__issues">
      ${issues.map(
        (issue) => html`<li>${formatIssueType(issue.issue_type)} <code class="outcome-panel__code">${issue.issue_type}</code></li>`,
      )}
    </ul>
  </div>`;
}

function latestRun(cell: PipelineCell) {
  if (!cell.latest_status || !cell.latest_finished_at) return "no finished run";
  return `${cell.latest_status.toLowerCase()}, ${finishedDay(cell.latest_finished_at)}`;
}

function renderStep(
  cell: PipelineCell,
  index: number,
  now: Date,
  canCancel: boolean,
  cancelling: Set<string>,
  onCancel: (pipelineRunId: string) => void,
) {
  const runId = cell.pipeline_run_id;
  const { latest, older } = splitIssues(cell.issues);
  return html`<section class="outcome-panel__step outcome-panel__step--${cell.outcome}">
    <h3 class="outcome-panel__step-title">${outcomeGlyph(cell.outcome)} ${index + 1}. ${PIPELINE_LABELS[cell.kind]}</h3>
    <p class="outcome-panel__meta">${latestRun(cell)}</p>
    ${isRunning(cell)
      ? html`<p class="outcome-panel__meta">
            ${runLine(cell, now)}
            ${canCancel && runId !== null
              ? html`<button
                  type="button"
                  class="civ-action-btn civ-action-btn--danger"
                  ?disabled=${cancelling.has(runId)}
                  @click=${() => onCancel(runId)}
                >${cancelling.has(runId) ? "cancelling" : "cancel"}</button>`
              : nothing}
          </p>
          <p class="outcome-panel__meta">The outcome is the previous run's.</p>`
      : nothing}
    ${issueList(latest.length === 1 ? "latest run, 1 issue" : `latest run, ${latest.length} issues`, latest)}
    ${issueList("still open from earlier runs", older)}
  </section>`;
}

export function renderOutcomePanel(
  row: JurisdictionPipelines | null,
  canCancel: boolean,
  cancelling: Set<string>,
  onCancel: (pipelineRunId: string) => void,
) {
  if (!row) return html`<p class="outcome-panel__empty">Pick a jurisdiction to see its runs and issues.</p>`;
  const now = new Date();
  return html`<div class="outcome-panel">
    <h2 class="outcome-panel__name">${row.jurisdiction_name}</h2>
    <p class="outcome-panel__ocdid">${row.jurisdiction_ocdid}</p>
    ${row.cells.map((cell, index) => renderStep(cell, index, now, canCancel, cancelling, onCancel))}
  </div>`;
}
