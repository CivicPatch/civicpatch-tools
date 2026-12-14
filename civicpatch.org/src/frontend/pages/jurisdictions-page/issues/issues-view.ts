import { html, nothing, type TemplateResult } from "lit-html";
import { renderInlineDetail } from "../../../components/inline-detail/inline-detail.js";
import { IssueRow, type Issue, type RowHandlers } from "../../issues-page/issue-row.js";
import { PIPELINE_RUN_ISSUES, SECTIONS } from "../../issues-page/issue-sections.js";
import { formatIssueType, pipelineLabel } from "../../issues-page/utils.js";
import { outcomeGlyph } from "../../issues-page/outcomes/outcome-cell.js";
import { REPORTED, isRunIssue, type IssueGroup, type IssueGroupKey } from "./group-issues.js";
import type { StepCell } from "./step-cells.js";
import type { ChangesetIssueRow } from "../../../schemas/issues.js";
import "../../issues-page/issue-details.js";

const COLUMNS = ["Issue", "Detail", "Flagged", "Date", "Actions"];

const REPORTED_GLYPH = html`<span class="outcome-glyph outcome-glyph--not_run" role="img" aria-label="Reported"
  ><i class="fa-solid fa-flag" aria-hidden="true"></i
></span>`;

export const groupAnchor = (key: IssueGroupKey) => `issues-${key}`;

function stepName(key: IssueGroupKey): string {
  return key === REPORTED ? "reviewers" : pipelineLabel(key);
}

function stepMark(step: StepCell): TemplateResult {
  return step.key === REPORTED ? REPORTED_GLYPH : outcomeGlyph(step.outcome);
}

function countLine(count: number, archived: boolean): string {
  if (!count) return "no issues";
  return archived ? `${count} archived` : `${count} open`;
}

export function renderStepCells(steps: StepCell[], archived: boolean): TemplateResult {
  return html`<ul class="jurisdiction-issues__steps" aria-label="Pipelines and reports">
    ${steps.map(
      (step) => html`<li>
        <a class="jurisdiction-issues__step jurisdiction-issues__step--${step.key === REPORTED ? REPORTED : step.outcome}"
          href="#${groupAnchor(step.key)}">
          <span class="jurisdiction-issues__step-name">${stepMark(step)} ${stepName(step.key)}</span>
          ${step.key === REPORTED ? nothing : html`<span class="jurisdiction-issues__step-meta">${step.lastRun}</span>`}
          <span class="jurisdiction-issues__step-meta">${countLine(step.count, archived)}</span>
        </a>
      </li>`,
    )}
  </ul>`;
}

function reportCells(issue: ChangesetIssueRow): TemplateResult {
  return html`
    <td><span class="issues-page__issue-report-title">${issue.issue.data.title}</span></td>
    <td class="issues-page__issue-detail">${issue.issue.data.body}</td>
  `;
}

export function issueCells(issue: Issue): TemplateResult {
  return isRunIssue(issue) ? SECTIONS[PIPELINE_RUN_ISSUES].cells(issue) : reportCells(issue);
}

function renderGroup(
  group: IssueGroup,
  steps: StepCell[],
  handlers: RowHandlers,
  onCloseDetails: () => void,
): TemplateResult {
  const step = steps.find((candidate) => candidate.key === group.key);
  return html`<tbody id=${groupAnchor(group.key)}>
    <tr class="jurisdiction-issues__group-head">
      <th colspan=${COLUMNS.length + 1} scope="rowgroup">
        <span class="jurisdiction-issues__step-name">
          ${step ? stepMark(step) : nothing} ${stepName(group.key)}
          ${step && step.key !== REPORTED ? html`<span class="jurisdiction-issues__step-meta">${step.lastRun}</span>` : nothing}
          ${group.total > group.issues.length
            ? html`<span class="jurisdiction-issues__step-meta">showing the newest ${group.issues.length} of ${group.total}</span>`
            : nothing}
        </span>
      </th>
    </tr>
    ${group.issues.length === 0
      ? html`<tr><td></td><td colspan=${COLUMNS.length} class="jurisdiction-issues__empty">No issues.</td></tr>`
      : group.issues.map(
          (issue) => html`
            ${IssueRow(issue, handlers)}
            ${handlers.isOpen(issue)
              ? html`<tr>
                  <td colspan=${COLUMNS.length + 1}>
                    ${renderInlineDetail(
                      formatIssueType(issue.issue.issue_type),
                      "close",
                      onCloseDetails,
                      html`<issue-details .issue=${issue}></issue-details>`,
                    )}
                  </td>
                </tr>`
              : nothing}
          `,
        )}
  </tbody>`;
}

export interface TableSelection {
  allSelected: boolean;
  anySelectable: boolean;
  onSelectAll: () => void;
}

export function renderIssuesTable(
  groups: IssueGroup[],
  steps: StepCell[],
  handlers: RowHandlers,
  selection: TableSelection,
  onCloseDetails: () => void,
): TemplateResult {
  return html`<table class="issues-page__issues-table">
    <thead>
      <tr>
        <th class="issues-page__issue-select">
          <label class="issues-page__pick">
            <input
              class="visually-hidden"
              type="checkbox"
              .checked=${selection.allSelected}
              ?disabled=${!selection.anySelectable}
              @change=${selection.onSelectAll}
              aria-label="Select every issue"
            />
          </label>
        </th>
        ${COLUMNS.map((column) => html`<th class=${column === "Flagged" ? "issues-page__issue-flag" : ""}>${column}</th>`)}
      </tr>
    </thead>
    ${groups.map((group) => renderGroup(group, steps, handlers, onCloseDetails))}
  </table>`;
}
