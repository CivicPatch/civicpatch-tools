import { PipelineKind } from "./pipeline-kinds.js";

export const ISSUE_TYPE = {
  PIPELINE_ERROR: "pipeline_error",
  NO_ROSTER_FOUND: "no_roster_found",
  DOMAIN_INACTIVE: "domain_inactive",
  DOMAIN_NAVIGATION_ERROR: "domain_navigation_error",
  USER_REPORTED: "user_reported",
  COST_CAP_REACHED: "cost_cap_reached",
  TIME_CAP_REACHED: "time_cap_reached",
  FEWER_THAN_EXPECTED: "fewer_than_expected",
  GOVERNING_LAW_NOT_FOUND: "governing_law_not_found",
  SOURCE_BLOCKED: "source_blocked",
  FORM_OF_GOVERNMENT_QUOTE_NOT_FOUND: "form_of_government_quote_not_found",
  NO_GOVERNING_LAW: "no_governing_law",
} as const;
export type IssueType = (typeof ISSUE_TYPE)[keyof typeof ISSUE_TYPE];

export const KNOWN_ISSUE_TYPES = [
  { value: ISSUE_TYPE.PIPELINE_ERROR, label: "Pipeline error" },
  { value: ISSUE_TYPE.TIME_CAP_REACHED, label: "Time cap reached" },
  { value: ISSUE_TYPE.GOVERNING_LAW_NOT_FOUND, label: "Governing law not found" },
  { value: ISSUE_TYPE.SOURCE_BLOCKED, label: "Source blocked" },
  { value: ISSUE_TYPE.FORM_OF_GOVERNMENT_QUOTE_NOT_FOUND, label: "Quote not found" },
  { value: ISSUE_TYPE.NO_GOVERNING_LAW, label: "No governing law" },
  { value: ISSUE_TYPE.COST_CAP_REACHED, label: "Cost cap reached" },
  { value: ISSUE_TYPE.NO_ROSTER_FOUND, label: "No roster found" },
  { value: ISSUE_TYPE.DOMAIN_INACTIVE, label: "Domain inactive" },
  { value: ISSUE_TYPE.DOMAIN_NAVIGATION_ERROR, label: "Navigation error" },
  { value: ISSUE_TYPE.FEWER_THAN_EXPECTED, label: "Fewer than expected" },
  { value: ISSUE_TYPE.USER_REPORTED, label: "User reported" },
];

export const REVIEWER = "reviewer";

// Mirrors ISSUE_TYPES' filed_by in shared/utils/issue_types.py.
export const ISSUE_TYPE_FILED_BY: Record<IssueType, PipelineKind[] | typeof REVIEWER> = {
  [ISSUE_TYPE.PIPELINE_ERROR]: [PipelineKind.GOVERNING_LAW, PipelineKind.ORGANIZATIONS, PipelineKind.PEOPLE],
  [ISSUE_TYPE.GOVERNING_LAW_NOT_FOUND]: [PipelineKind.GOVERNING_LAW, PipelineKind.ORGANIZATIONS],
  [ISSUE_TYPE.SOURCE_BLOCKED]: [PipelineKind.GOVERNING_LAW, PipelineKind.PEOPLE],
  [ISSUE_TYPE.FORM_OF_GOVERNMENT_QUOTE_NOT_FOUND]: [PipelineKind.GOVERNING_LAW],
  [ISSUE_TYPE.NO_GOVERNING_LAW]: [PipelineKind.ORGANIZATIONS],
  [ISSUE_TYPE.COST_CAP_REACHED]: [PipelineKind.ORGANIZATIONS, PipelineKind.PEOPLE],
  [ISSUE_TYPE.TIME_CAP_REACHED]: [PipelineKind.GOVERNING_LAW, PipelineKind.ORGANIZATIONS, PipelineKind.PEOPLE],
  [ISSUE_TYPE.NO_ROSTER_FOUND]: [PipelineKind.PEOPLE],
  [ISSUE_TYPE.DOMAIN_INACTIVE]: [PipelineKind.PEOPLE],
  [ISSUE_TYPE.DOMAIN_NAVIGATION_ERROR]: [PipelineKind.PEOPLE],
  [ISSUE_TYPE.FEWER_THAN_EXPECTED]: [PipelineKind.PEOPLE],
  [ISSUE_TYPE.USER_REPORTED]: REVIEWER,
};
