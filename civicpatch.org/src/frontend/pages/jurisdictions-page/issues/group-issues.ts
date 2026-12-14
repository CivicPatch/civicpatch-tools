import { PIPELINE_KINDS, type PipelineKind } from "../../../schemas/pipeline-kinds.js";
import type { IssueListRow, RunIssueRow } from "../../../schemas/issues.js";
import { CHANGESET_ISSUES, PIPELINE_RUN_ISSUES, SECTIONS } from "../../issues-page/issue-sections.js";

export const REPORTED = "reported";
export type IssueGroupKey = PipelineKind | typeof REPORTED;

export const ISSUE_GROUP_KEYS: IssueGroupKey[] = [...PIPELINE_KINDS, REPORTED];

export interface IssueGroup {
  key: IssueGroupKey;
  issues: IssueListRow[];
  total: number;
}

export interface GroupQuery {
  kind: typeof PIPELINE_RUN_ISSUES | typeof CHANGESET_ISSUES;
  pipelineKind: PipelineKind | null;
}

export function isRunIssue(issue: IssueListRow): issue is RunIssueRow {
  return "pipeline_kind" in issue;
}

export function groupQuery(key: IssueGroupKey): GroupQuery {
  if (key === REPORTED) return { kind: CHANGESET_ISSUES, pipelineKind: null };
  return { kind: PIPELINE_RUN_ISSUES, pipelineKind: key };
}

export function emptyGroups(): IssueGroup[] {
  return ISSUE_GROUP_KEYS.map((key) => ({ key, issues: [], total: 0 }));
}

export function withFlag(groups: IssueGroup[], issueId: string, isFlagged: boolean): IssueGroup[] {
  return groups.map((group) => ({
    ...group,
    issues: group.issues.map((issue) => (issue.id === issueId ? { ...issue, is_flagged: isFlagged } : issue)),
  }));
}

export function dismissConsequence(picked: IssueListRow[]): string {
  const sentences: string[] = [];
  if (picked.some(isRunIssue)) sentences.push(SECTIONS[PIPELINE_RUN_ISSUES].consequence);
  if (picked.some((issue) => !isRunIssue(issue))) sentences.push(SECTIONS[CHANGESET_ISSUES].consequence);
  return sentences.join(" ");
}
