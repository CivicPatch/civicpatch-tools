import { describe, expect, it } from "vitest";

import { ISSUE_TYPE } from "../schemas/issue-types.js";
import { PipelineKind } from "../schemas/pipeline-kinds.js";
import { PipelineOutcome } from "../schemas/pipeline-outcome.js";
import {
  OutcomeList,
  cellQuery,
  cellSummary,
  filtersFromUrl,
  filtersToUrl,
  rowsQuery,
  splitIssues,
  type OutcomeFilters,
  type PipelineCell,
  type RailPicks,
} from "../pages/issues-page/outcomes/outcomes-model.js";

const cell = (extra: Partial<PipelineCell> = {}): PipelineCell => ({
  kind: PipelineKind.PEOPLE,
  pipeline_run_id: null,
  status: null,
  progress: null,
  started_at: null,
  outcome: PipelineOutcome.OK,
  latest_run_id: "latest",
  latest_status: "SUCCESS",
  latest_finished_at: "2026-12-01T00:00:00Z",
  issues: [],
  ...extra,
});

const issue = (issue_type: string, from_latest_run = true) => ({ pipeline_run_id: "r", issue_type, from_latest_run });

const filters = (extra: Partial<OutcomeFilters> = {}): OutcomeFilters => ({
  list: OutcomeList.ISSUES,
  outcomes: [],
  running: false,
  name_query: "",
  step: null,
  ...extra,
});

const picks = (extra: Partial<RailPicks> = {}): RailPicks => ({
  stateCode: "",
  pipeline: null,
  issueTypes: [],
  ...extra,
});

const FAILED_AND_WARNING = [PipelineOutcome.FAILED, PipelineOutcome.WARNING];

describe("cellSummary", () => {
  it("names the heaviest of the latest run's issues and counts the rest", () => {
    const summary = cellSummary(
      cell({ issues: [issue(ISSUE_TYPE.COST_CAP_REACHED), issue(ISSUE_TYPE.PIPELINE_ERROR), issue(ISSUE_TYPE.SOURCE_BLOCKED, false)] }),
    );
    expect(summary).toEqual({ name: "Cost cap reached", more: 2, older: false });
  });

  it("falls back to issues still open from earlier runs", () => {
    expect(cellSummary(cell({ issues: [issue(ISSUE_TYPE.SOURCE_BLOCKED, false)] }))).toEqual({
      name: "Source blocked",
      more: 0,
      older: true,
    });
  });

  it("is nothing when no issue is pending", () => {
    expect(cellSummary(cell())).toBeNull();
  });

  it("shows a type it does not know by its code", () => {
    expect(cellSummary(cell({ issues: [issue("retired_type")] }))?.name).toBe("retired_type");
  });
});

describe("splitIssues", () => {
  it("parts the latest run's issues from those still open from earlier runs, in order", () => {
    const first = issue(ISSUE_TYPE.SOURCE_BLOCKED, false);
    const latest = issue(ISSUE_TYPE.PIPELINE_ERROR);
    const second = issue(ISSUE_TYPE.COST_CAP_REACHED, false);
    expect(splitIssues([first, latest, second])).toEqual({ latest: [latest], older: [first, second] });
  });
});

describe("cellQuery", () => {
  it("sends the ticked outcomes and the name, and nothing when nothing is picked", () => {
    const params = cellQuery(filters({ outcomes: FAILED_AND_WARNING, name_query: "ced" }));
    expect([params.getAll("outcome"), params.get("q"), params.get("running")]).toEqual([FAILED_AND_WARNING, "ced", null]);
    expect(cellQuery(filters()).toString()).toBe("");
  });

  it("sends running in place of the outcomes", () => {
    const params = cellQuery(filters({ running: true, outcomes: FAILED_AND_WARNING }));
    expect([params.get("running"), params.getAll("outcome")]).toEqual(["true", []]);
  });
});

describe("rowsQuery", () => {
  it("asks for the ticked outcomes and the rail's pipeline and issue types", () => {
    const rail = picks({ stateCode: "wa", pipeline: PipelineKind.ORGANIZATIONS, issueTypes: [ISSUE_TYPE.COST_CAP_REACHED, ISSUE_TYPE.PIPELINE_ERROR] });
    const params = rowsQuery(filters({ outcomes: FAILED_AND_WARNING }), rail, 2, 25);
    expect(params.getAll("outcome")).toEqual(FAILED_AND_WARNING);
    expect(params.getAll("issue_type")).toEqual([ISSUE_TYPE.COST_CAP_REACHED, ISSUE_TYPE.PIPELINE_ERROR]);
    expect([params.get("pipeline"), params.get("state_code"), params.get("page")]).toEqual([PipelineKind.ORGANIZATIONS, "wa", "2"]);
  });

  it("asks only for running, the pipeline and its step, when running", () => {
    const rail = picks({ pipeline: PipelineKind.PEOPLE, issueTypes: [ISSUE_TYPE.PIPELINE_ERROR] });
    const params = rowsQuery(filters({ running: true, step: "CRAWL_PAGE", outcomes: FAILED_AND_WARNING }), rail, 1, 25);
    expect([params.getAll("outcome"), params.getAll("issue_type")]).toEqual([[], []]);
    expect([params.get("running"), params.get("pipeline"), params.get("step")]).toEqual(["true", PipelineKind.PEOPLE, "CRAWL_PAGE"]);
  });

  it("leaves the step out with no pipeline picked", () => {
    expect(rowsQuery(filters({ running: true, step: "CRAWL_PAGE" }), picks(), 1, 25).get("step")).toBeNull();
  });
});

describe("filters in the URL", () => {
  it("opens on the issues with every outcome", () => {
    expect(filtersFromUrl("")).toEqual(filters());
  });

  it("round-trips every pick and keeps the page's other params", () => {
    const picked = filters({ list: OutcomeList.JURISDICTIONS, outcomes: [PipelineOutcome.OK], name_query: "ced", running: true, step: "X" });
    const search = filtersToUrl(picked, "state=wa&pipeline=people_collector");
    expect(new URLSearchParams(search).get("state")).toBe("wa");
    expect(new URLSearchParams(search).get("pipeline")).toBe("people_collector");
    expect(filtersFromUrl(search)).toEqual(picked);
  });

  it("drops an outcome it does not know", () => {
    expect(filtersFromUrl("outcome=blocked&outcome=ok").outcomes).toEqual([PipelineOutcome.OK]);
  });
});
