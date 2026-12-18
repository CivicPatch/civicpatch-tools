import { describe, it, expect } from "vitest";
import { issueTypeGroups } from "../pages/issues-page/utils.js";
import { ISSUE_TYPE } from "../schemas/issue-types.ts";
import { PipelineKind } from "../schemas/pipeline-kinds.ts";

const valuesByGroup = (groups: { label: string; types: { value: string }[] }[]) =>
  groups.map(({ label, types }) => [label, types.map(({ value }) => value)]);

describe("issueTypeGroups", () => {
  it("lists a type under every pipeline that files it, and one filed by all under any run", () => {
    expect(valuesByGroup(issueTypeGroups(""))).toEqual([
      ["any run", [ISSUE_TYPE.PIPELINE_ERROR, ISSUE_TYPE.TIME_CAP_REACHED]],
      [
        "1 governing law",
        [ISSUE_TYPE.GOVERNING_LAW_NOT_FOUND, ISSUE_TYPE.SOURCE_BLOCKED, ISSUE_TYPE.FORM_OF_GOVERNMENT_QUOTE_NOT_FOUND],
      ],
      ["2 organizations", [ISSUE_TYPE.GOVERNING_LAW_NOT_FOUND, ISSUE_TYPE.NO_GOVERNING_LAW, ISSUE_TYPE.COST_CAP_REACHED]],
      [
        "3 people",
        [
          ISSUE_TYPE.SOURCE_BLOCKED,
          ISSUE_TYPE.COST_CAP_REACHED,
          ISSUE_TYPE.NO_ROSTER_FOUND,
          ISSUE_TYPE.DOMAIN_INACTIVE,
          ISSUE_TYPE.DOMAIN_NAVIGATION_ERROR,
          ISSUE_TYPE.FEWER_THAN_EXPECTED,
        ],
      ],
    ]);
  });

  it("keeps only the picked pipeline's group beside any run", () => {
    const labels = issueTypeGroups(PipelineKind.ORGANIZATIONS).map(({ label }) => label);
    expect(labels).toEqual(["any run", "2 organizations"]);
  });
});
