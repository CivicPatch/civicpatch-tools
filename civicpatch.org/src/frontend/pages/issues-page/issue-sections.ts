import { html, TemplateResult } from "lit-html";
import type { Issue } from "./issue-row.js";
import { ISSUE_TYPE } from "../../schemas/issue-types.js";
import { formatIssueType } from "./utils.js";

// Two sections over the same table machinery — a run's failure is dismissed and re-scraped, a
// person's report is read — so one component, two configurations.
export const PIPELINE_RUN_ISSUES = "pipeline_run";
export const CHANGESET_ISSUES = "changeset";

export type SectionConfig = {
  title: string;
  archivedTitle: string;
  empty: string;
  /** URL param prefix, so the two sections can be paged independently in one link. */
  urlPrefix: string;
  /** What dismissing actually does, said out loud in the confirm. */
  consequence: string;
  columns: string[];
  cells: (issue: Issue) => TemplateResult;
};

export const SECTIONS: Record<string, SectionConfig> = {
  [PIPELINE_RUN_ISSUES]: {
    title: "Pipeline issues",
    archivedTitle: "Archived pipeline issues",
    empty: "No pipeline issues.",
    urlPrefix: "pipeline",
    consequence:
      "Their jurisdictions go back into the scrape queue, so this also means “re-scrape these”.",
    columns: ["Type", "Detail"],
    cells: (issue) => html`
      <td>
        <span class="issues-page__issue-type-chip issues-page__issue-type-chip--${issue.issue.issue_type.replace(/_/g, "-")}">
          ${formatIssueType(issue.issue.issue_type)}
        </span>
      </td>
      <td class="issues-page__issue-detail">
        ${issue.issue.issue_type === ISSUE_TYPE.PIPELINE_ERROR ? issue.issue.data.error : ""}
      </td>
    `,
  },
  [CHANGESET_ISSUES]: {
    title: "Reported by reviewers",
    archivedTitle: "Archived reports",
    empty: "Nothing reported.",
    urlPrefix: "reported",
    consequence: "Their changesets go back into the review queue.",
    columns: ["Report"],
    cells: (issue) =>
      issue.issue.issue_type === ISSUE_TYPE.USER_REPORTED
        ? html`
          <td class="issues-page__issue-report">
            <span class="issues-page__issue-report-title">${issue.issue.data.title}</span>
            ${issue.issue.data.body
              ? html`<span class="issues-page__issue-report-body">${issue.issue.data.body}</span>`
              : null}
          </td>
        `
        : html`<td class="issues-page__issue-report"></td>`,
  },
};
