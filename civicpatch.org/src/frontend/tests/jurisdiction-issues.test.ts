import { describe, expect, it } from "vitest";

import { ISSUE_TYPE } from "../schemas/issue-types.js";
import { PipelineKind } from "../schemas/pipeline-kinds.js";
import { PipelineOutcome } from "../schemas/pipeline-outcome.js";
import type { ChangesetIssueRow, RunIssueRow } from "../schemas/issues.js";
import { SECTIONS, CHANGESET_ISSUES, PIPELINE_RUN_ISSUES } from "../pages/issues-page/issue-sections.js";
import type { PipelineCell } from "../pages/issues-page/outcomes/outcomes-model.js";
import { REPORTED, dismissConsequence, emptyGroups, groupQuery, withFlag, type IssueGroup } from "../pages/jurisdictions-page/issues/group-issues.js";
import { stepCells } from "../pages/jurisdictions-page/issues/step-cells.js";
import { countIssues, placeCells, summaryLine, worstOutcome } from "../pages/jurisdictions-page/issues/issue-summary.js";
import { jurisdictionSection } from "../components/section-nav/index.js";

const fields = (id: string) => ({
  id,
  status: "pending",
  resolved_at: null,
  created_at: "2026-12-10T00:00:00Z",
  is_flagged: false,
  states: ["NH"],
  jurisdictions: [],
  changeset_id: null,
});

const runIssue = (id: string, pipeline_kind: PipelineKind): RunIssueRow => ({
  ...fields(id),
  pipeline_run_id: "run",
  pipeline_kind,
  issue: { issue_type: ISSUE_TYPE.PIPELINE_ERROR, data: { error: "boom" } },
});

const report = (id: string): ChangesetIssueRow => ({
  ...fields(id),
  issue: {
    issue_type: ISSUE_TYPE.USER_REPORTED,
    data: { title: "t", body: "b", github_issue_url: "", github_issue_number: 1, reported_by_user_id: "u" },
  },
});

const cell = (kind: PipelineKind, extra: Partial<PipelineCell> = {}): PipelineCell => ({
  kind,
  pipeline_run_id: null,
  status: null,
  progress: null,
  started_at: null,
  outcome: PipelineOutcome.OK,
  latest_run_id: "latest",
  latest_status: "SUCCESS",
  latest_finished_at: "2026-12-10T12:00:00Z",
  issues: [],
  ...extra,
});

describe("groupQuery", () => {
  it("asks for each pipeline's run issues on their own, and the reports by kind", () => {
    expect(groupQuery(PipelineKind.PEOPLE)).toEqual({ kind: PIPELINE_RUN_ISSUES, pipelineKind: PipelineKind.PEOPLE });
    expect(groupQuery(REPORTED)).toEqual({ kind: CHANGESET_ISSUES, pipelineKind: null });
  });

  it("starts with the three pipelines in run order, then the reports", () => {
    expect(emptyGroups().map((group) => group.key)).toEqual([
      PipelineKind.GOVERNING_LAW,
      PipelineKind.ORGANIZATIONS,
      PipelineKind.PEOPLE,
      REPORTED,
    ]);
  });
});

describe("withFlag", () => {
  it("flags the one issue and leaves the rest as they were", () => {
    const groups: IssueGroup[] = [
      { key: PipelineKind.PEOPLE, issues: [runIssue("a", PipelineKind.PEOPLE), runIssue("b", PipelineKind.PEOPLE)], total: 2 },
      { key: REPORTED, issues: [report("r")], total: 1 },
    ];
    const flagged = withFlag(groups, "r", true);
    expect(flagged.flatMap((group) => group.issues.map((issue) => [issue.id, issue.is_flagged]))).toEqual([
      ["a", false],
      ["b", false],
      ["r", true],
    ]);
    expect(groups[1].issues[0].is_flagged).toBe(false);
  });
});

describe("dismissConsequence", () => {
  it("names what dismissing does to each kind picked, and only those", () => {
    const run = SECTIONS[PIPELINE_RUN_ISSUES].consequence;
    const reported = SECTIONS[CHANGESET_ISSUES].consequence;
    expect(dismissConsequence([runIssue("a", PipelineKind.PEOPLE)])).toBe(run);
    expect(dismissConsequence([report("b")])).toBe(reported);
    expect(dismissConsequence([report("b"), runIssue("a", PipelineKind.PEOPLE)])).toBe(`${run} ${reported}`);
  });
});

describe("stepCells", () => {
  it("gives each pipeline its outcome, last run and every issue it has, then the reports' count", () => {
    const groups: IssueGroup[] = [
      { key: PipelineKind.PEOPLE, issues: [runIssue("a", PipelineKind.PEOPLE)], total: 120 },
      { key: REPORTED, issues: [report("r")], total: 1 },
    ];
    const steps = stepCells(
      [
        cell(PipelineKind.GOVERNING_LAW, { latest_finished_at: null, latest_run_id: null, outcome: PipelineOutcome.NOT_RUN }),
        cell(PipelineKind.ORGANIZATIONS, { pipeline_run_id: "now" }),
        cell(PipelineKind.PEOPLE, { outcome: PipelineOutcome.FAILED }),
      ],
      groups,
    );
    expect(steps).toEqual([
      { key: PipelineKind.GOVERNING_LAW, outcome: PipelineOutcome.NOT_RUN, lastRun: "not run", count: 0 },
      { key: PipelineKind.ORGANIZATIONS, outcome: PipelineOutcome.OK, lastRun: "running", count: 0 },
      { key: PipelineKind.PEOPLE, outcome: PipelineOutcome.FAILED, lastRun: expect.stringMatching(/^last run .*2026/), count: 120 },
      { key: REPORTED, count: 1 },
    ]);
  });
});

describe("issue summary", () => {
  it("takes the worst of the pipelines' outcomes", () => {
    expect(
      worstOutcome([cell(PipelineKind.GOVERNING_LAW, { outcome: PipelineOutcome.WARNING }), cell(PipelineKind.PEOPLE, { outcome: PipelineOutcome.FAILED })]),
    ).toBe(PipelineOutcome.FAILED);
    expect(worstOutcome([cell(PipelineKind.PEOPLE)])).toBe(PipelineOutcome.OK);
  });

  it("treats a place with no pipelines listed, an inactive one, as not run", () => {
    expect(placeCells([])).toEqual([]);
    expect(worstOutcome(placeCells([]))).toBe(PipelineOutcome.NOT_RUN);
    expect(placeCells([{ cells: [cell(PipelineKind.PEOPLE)] }])).toHaveLength(1);
  });

  it("adds up the counts by type", () => {
    expect(countIssues({ [ISSUE_TYPE.PIPELINE_ERROR]: 2, [ISSUE_TYPE.SOURCE_BLOCKED]: 1 })).toBe(3);
  });

  it("says how many are open by kind, or that none are", () => {
    expect(summaryLine({ outcome: PipelineOutcome.FAILED, pipelineCount: 2, reportCount: 1 })).toBe("3 open: 2 pipeline, 1 reported");
    expect(summaryLine({ outcome: PipelineOutcome.OK, pipelineCount: 0, reportCount: 0 })).toBe("no open issues");
  });
});

describe("jurisdictionSection", () => {
  it("links the issues page for maintainers only", () => {
    const labels = (permissions: object) =>
      jurisdictionSection("ocd-jurisdiction/x", "/a", "/i", permissions).map((item) => item.label);
    expect(labels({ can_view_jurisdiction_issues: true })).toEqual(["details", "activity", "issues"]);
    expect(labels({ can_view_jurisdiction_issues: false })).toEqual(["details", "activity"]);
  });
});
