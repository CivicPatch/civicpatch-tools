import { describe, expect, it } from "vitest";
import type { TemplateResult } from "lit-html";

import { issueDataRows } from "../components/issue-data/issue-data.js";
import { ISSUE_TYPE } from "../schemas/issue-types.js";
import { type LawMissIssue, type QuoteMissIssue } from "../schemas/issues.js";

const miss = (laws?: LawMissIssue["data"]["laws"]): LawMissIssue => ({
  issue_type: ISSUE_TYPE.GOVERNING_LAW_NOT_FOUND,
  data: { missing: "charter", tried: [], skipped_urls: [], laws },
});

const labels = (issue: LawMissIssue) => issueDataRows(issue).map(([label]) => label);

describe("a governing-law miss", () => {
  it("names the laws the run started from", () => {
    const issue = miss([{ kind: "charter", url: "https://www.oaklandca.gov/charter" }]);

    expect(labels(issue)).toEqual(["missing", "laws"]);
  });

  it("has no laws row when it carries none, or was filed before misses carried them", () => {
    expect(labels(miss([]))).toEqual(["missing"]);
    expect(labels(miss())).toEqual(["missing"]);
  });
});

const flat = (value: unknown): string => {
  if (Array.isArray(value)) return value.map(flat).join("");
  const template = value as TemplateResult;
  if (template?.strings) return template.strings.map((text, at) => text + flat(template.values[at] ?? "")).join("");
  return String(value);
};

describe("a quote not found", () => {
  it("lists each chapter with its quote, linked to its page", () => {
    const url = "https://gc.nh.gov/rsa/html/III/41/41-mrg.htm";
    const issue: QuoteMissIssue = {
      issue_type: ISSUE_TYPE.FORM_OF_GOVERNMENT_QUOTE_NOT_FOUND,
      data: { unverified_marks: [{ title: "Title III", chapter: "41", source_url: url, quote: "The mayor" }] },
    };

    const [[label, value]] = issueDataRows(issue);

    expect(label).toBe("not found");
    expect(flat(value)).toContain(`<li>Title III, chapter 41: "The mayor" <a href=${url}`);
  });
});
