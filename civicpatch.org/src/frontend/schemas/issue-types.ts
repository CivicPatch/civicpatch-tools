export const ISSUE_TYPE = {
  PIPELINE_ERROR: "pipeline_error",
  NO_ROSTER_FOUND: "no_roster_found",
  DOMAIN_INACTIVE: "domain_inactive",
  DOMAIN_NAVIGATION_ERROR: "domain_navigation_error",
  USER_REPORTED: "user_reported",
  COST_CAP_REACHED: "cost_cap_reached",
  FEWER_THAN_EXPECTED: "fewer_than_expected",
  GOVERNING_LAW_NOT_FOUND: "governing_law_not_found",
  SOURCE_BLOCKED: "source_blocked",
  NO_GOVERNING_LAW: "no_governing_law",
} as const;
export type IssueType = (typeof ISSUE_TYPE)[keyof typeof ISSUE_TYPE];

export const KNOWN_ISSUE_TYPES = [
  { value: ISSUE_TYPE.PIPELINE_ERROR, label: "Pipeline error" },
  { value: ISSUE_TYPE.NO_ROSTER_FOUND, label: "No roster found" },
  { value: ISSUE_TYPE.DOMAIN_INACTIVE, label: "Domain inactive" },
  { value: ISSUE_TYPE.DOMAIN_NAVIGATION_ERROR, label: "Navigation error" },
  { value: ISSUE_TYPE.USER_REPORTED, label: "User reported" },
  { value: ISSUE_TYPE.COST_CAP_REACHED, label: "Cost cap reached" },
  { value: ISSUE_TYPE.GOVERNING_LAW_NOT_FOUND, label: "Governing law not found" },
  { value: ISSUE_TYPE.SOURCE_BLOCKED, label: "Source blocked" },
  { value: ISSUE_TYPE.NO_GOVERNING_LAW, label: "No governing law" },
];
