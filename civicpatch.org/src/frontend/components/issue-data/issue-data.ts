import { html, type TemplateResult } from "lit-html";
import { ISSUE_TYPE } from "../../schemas/issue-types.js";
import { TRIED_REASON_LABEL, type Law, type TriedUrl } from "../../schemas/governing-law.js";
import type { CostCapIssue, LastSeen, RunIssue, UnverifiedMark } from "../../schemas/issues.js";
import "./issue-data.css";

export type IssueDataRow = [label: string, value: string | TemplateResult];

const code = (text: string) => html`<code>${text}</code>`;

const link = (url: string) => html`<a href=${url} target="_blank" rel="noopener noreferrer">${url}</a>`;

const triedList = (tried: TriedUrl[]) =>
  html`<ul class="issue-data__urls">
    ${tried.map((attempt) => html`<li>${link(attempt.url)} ${TRIED_REASON_LABEL[attempt.reason]}</li>`)}
  </ul>`;

const urlList = (urls: string[]) =>
  html`<ul class="issue-data__urls">${urls.map((url) => html`<li>${link(url)}</li>`)}</ul>`;

// An issue filed before a law needed a link carries one without.
const lawItem = (source: Law) => html`<li>${source.kind}${source.url ? html` ${link(source.url)}` : ""}</li>`;

const lawRows = (sources: Law[] | undefined): IssueDataRow[] =>
  sources?.length ? [["laws", html`<ul class="issue-data__urls">${sources.map(lawItem)}</ul>`]] : [];

const markItem = (mark: UnverifiedMark) =>
  html`<li>${mark.title}, chapter ${mark.chapter}: "${mark.quote}" ${link(mark.source_url)}</li>`;

const optional = (label: string, value: string | null | undefined): IssueDataRow[] =>
  value ? [[label, code(value)]] : [];

const lastSeenRows = (lastSeen: LastSeen | null | undefined): IssueDataRow[] =>
  lastSeen
    ? [["last seen", lastSeen.progress == null ? lastSeen.status : `${lastSeen.status}, ${lastSeen.progress}%`]]
    : [];

function costCapRows(issue: CostCapIssue): IssueDataRow[] {
  if (!("cap_usd" in issue.data)) return [];
  const { spent_usd, cap_usd, unfinished } = issue.data;
  return [
    ["spent", `$${spent_usd} of $${cap_usd}`],
    ...(unfinished.length ? [["unread pages", urlList(unfinished)] as IssueDataRow] : []),
  ];
}

function typeRows(issue: RunIssue): IssueDataRow[] {
  switch (issue.issue_type) {
    case ISSUE_TYPE.PIPELINE_ERROR:
      return [
        ["error", code(issue.data.error)],
        ...optional("failed state", issue.data.failed_state),
        ...optional("reported step", issue.data.reported_error_step),
      ];
    case ISSUE_TYPE.GOVERNING_LAW_NOT_FOUND:
    case ISSUE_TYPE.SOURCE_BLOCKED:
    case ISSUE_TYPE.NO_ROSTER_FOUND:
    case ISSUE_TYPE.DOMAIN_INACTIVE:
      return [
        ["missing", issue.data.missing],
        ...(issue.data.tried.length ? [["tried", triedList(issue.data.tried)] as IssueDataRow] : []),
        ...(issue.data.skipped_urls.length ? [["skipped", urlList(issue.data.skipped_urls)] as IssueDataRow] : []),
        ...lawRows(issue.data.laws),
      ];
    case ISSUE_TYPE.FORM_OF_GOVERNMENT_QUOTE_NOT_FOUND:
      return [["not found", html`<ul class="issue-data__urls">${issue.data.unverified_marks.map(markItem)}</ul>`]];
    case ISSUE_TYPE.DOMAIN_NAVIGATION_ERROR:
      return [["failure", code(issue.data.failure_reason)], ...optional("failure source", issue.data.failure_source)];
    case ISSUE_TYPE.FEWER_THAN_EXPECTED:
      return [["found", `${issue.data.found} of ${issue.data.expected}`]];
    case ISSUE_TYPE.COST_CAP_REACHED:
      return costCapRows(issue);
    case ISSUE_TYPE.TIME_CAP_REACHED:
      return [["cap", `${issue.data.cap_minutes} minutes`]];
    case ISSUE_TYPE.NO_GOVERNING_LAW:
      return [];
  }
}

export const issueDataRows = (issue: RunIssue): IssueDataRow[] => [
  ...typeRows(issue),
  ...lastSeenRows(issue.data.last_seen),
];
