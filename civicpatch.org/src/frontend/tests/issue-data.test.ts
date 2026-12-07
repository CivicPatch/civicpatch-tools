import { describe, expect, it } from "vitest";

import { issueDataRows } from "../components/issue-data/issue-data.js";
import { ISSUE_TYPE } from "../schemas/issue-types.js";
import { type LawMissIssue } from "../schemas/issues.js";

const miss = (law_sources?: LawMissIssue["data"]["law_sources"]): LawMissIssue => ({
  issue_type: ISSUE_TYPE.GOVERNING_LAW_NOT_FOUND,
  data: { missing: "charter", tried: [], skipped_urls: [], law_sources },
});

const labels = (issue: LawMissIssue) => issueDataRows(issue).map(([label]) => label);

describe("a governing-law miss", () => {
  it("names the law sources the run started from", () => {
    const issue = miss([{ kind: "charter", listed_by: "CA DIR compliant charter cities" }]);

    expect(labels(issue)).toEqual(["missing", "law sources"]);
  });

  it("has no law sources row when it carries none, or was filed before misses carried them", () => {
    expect(labels(miss([]))).toEqual(["missing"]);
    expect(labels(miss())).toEqual(["missing"]);
  });
});
