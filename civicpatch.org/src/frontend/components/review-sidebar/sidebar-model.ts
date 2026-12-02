import { isChecked, type IssueChecks } from "../review/issue-checks.js";
import { type Issue } from "../fields/field-model.js";

// The checklist's pure rules — the decisions that can be wrong, kept where
// vitest can reach them. It runs in a node environment, so anything asserting on
// rendered markup belongs in e2e instead. The source-table rules live with the
// component that draws them, in ../roster-turnover.

export function checkedCount(issues: Issue[], checks: IssueChecks): number {
  return issues.filter((issue) => isChecked(checks, issue)).length;
}
