// Mirrors civicpatch.org/src/core/pipeline_run_issues/issue.py and schemas/issues.py.
import { ISSUE_TYPE } from "./issue-types.js";
import type { Law, TriedUrl } from "./governing-law.js";
import type { PipelineKind } from "./pipeline-kinds.js";

export interface LastSeen {
  status: string;
  progress?: number | null;
}

interface IssueDetail {
  last_seen?: LastSeen | null;
}

export interface FailureDetail extends IssueDetail {
  error: string;
  failed_state?: string | null;
  reported_error_step?: string | null;
}

export interface MissDetail extends IssueDetail {
  missing: string;
  tried: TriedUrl[];
  skipped_urls: string[];
  // Absent on issues filed before misses carried them.
  laws?: Law[];
}

export interface UnverifiedMark {
  title: string;
  chapter: string;
  source_url: string;
  quote: string;
}

export interface UnverifiedMarksDetail extends IssueDetail {
  unverified_marks: UnverifiedMark[];
}

export interface NavigationFailureDetail extends IssueDetail {
  failure_reason: string;
  failure_source?: string | null;
}

export interface Shortfall extends IssueDetail {
  found: number;
  expected: number;
}

// Decimals arrive as strings.
export interface CostCapDetail extends IssueDetail {
  spent_usd: string;
  cap_usd: string;
  unfinished: string[];
}

export interface TimeCapDetail extends IssueDetail {
  cap_minutes: number;
}

export interface PipelineErrorIssue {
  issue_type: typeof ISSUE_TYPE.PIPELINE_ERROR;
  data: FailureDetail;
}

export interface LawMissIssue {
  issue_type: typeof ISSUE_TYPE.GOVERNING_LAW_NOT_FOUND;
  data: MissDetail;
}

export interface SourceBlockedIssue {
  issue_type: typeof ISSUE_TYPE.SOURCE_BLOCKED;
  data: MissDetail;
}

export interface QuoteMissIssue {
  issue_type: typeof ISSUE_TYPE.FORM_OF_GOVERNMENT_QUOTE_NOT_FOUND;
  data: UnverifiedMarksDetail;
}

export interface NoDetailIssue {
  issue_type: typeof ISSUE_TYPE.NO_GOVERNING_LAW;
  data: IssueDetail;
}

// No cap on rows pipeline 3 filed before it reported one.
export interface CostCapIssue {
  issue_type: typeof ISSUE_TYPE.COST_CAP_REACHED;
  data: CostCapDetail | IssueDetail;
}

export interface TimeCapIssue {
  issue_type: typeof ISSUE_TYPE.TIME_CAP_REACHED;
  data: TimeCapDetail;
}

export interface RosterMissIssue {
  issue_type: typeof ISSUE_TYPE.NO_ROSTER_FOUND | typeof ISSUE_TYPE.DOMAIN_INACTIVE;
  data: MissDetail;
}

export interface NavigationErrorIssue {
  issue_type: typeof ISSUE_TYPE.DOMAIN_NAVIGATION_ERROR;
  data: NavigationFailureDetail;
}

export interface ShortfallIssue {
  issue_type: typeof ISSUE_TYPE.FEWER_THAN_EXPECTED;
  data: Shortfall;
}

export type RunIssue =
  | PipelineErrorIssue
  | LawMissIssue
  | SourceBlockedIssue
  | QuoteMissIssue
  | NoDetailIssue
  | CostCapIssue
  | TimeCapIssue
  | RosterMissIssue
  | NavigationErrorIssue
  | ShortfallIssue;

export interface UserReportedIssue {
  issue_type: typeof ISSUE_TYPE.USER_REPORTED;
  data: {
    title: string;
    body: string;
    github_issue_url: string;
    github_issue_number: number;
    reported_by_user_id: string;
  };
}

export interface IssueJurisdiction {
  jurisdiction_ocdid: string;
  name: string;
  state: string;
}

interface IssueRowFields {
  id: string;
  status: string;
  resolved_at: string | null;
  created_at: string | null;
  is_flagged: boolean;
  states: string[];
  jurisdictions: IssueJurisdiction[];
  changeset_id: string | null;
}

export interface RunIssueRow extends IssueRowFields {
  pipeline_run_id: string;
  pipeline_kind: PipelineKind;
  issue: RunIssue;
}

export interface ChangesetIssueRow extends IssueRowFields {
  issue: UserReportedIssue;
}

export type IssueListRow = RunIssueRow | ChangesetIssueRow;
