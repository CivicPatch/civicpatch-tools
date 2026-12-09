import { describe, expect, it } from "vitest";

import { isWebLink, linkError, withSaved, without } from "../pages/jurisdictions-page/governing-law/laws-model.js";
import type { SavedLaw } from "../schemas/governing-law.js";

const law = (id: string, overrides: Partial<SavedLaw> = {}): SavedLaw => ({
  id,
  jurisdiction_ocdid: "ocd-jurisdiction/country:us/state:vt/place:stowe/government",
  kind: "charter",
  url: `https://example.gov/${id}`,
  name: null,
  citation: null,
  source_url: null,
  added_by_user_id: "user-1",
  pipeline_run_id: null,
  part_of_law_id: null,
  ...overrides,
});

describe("the laws list after a write", () => {
  it("ends with a saved law of a kind the place lacked", () => {
    expect(withSaved([law("a")], law("b", { kind: "code" })).map((each) => each.id)).toEqual(["a", "b"]);
  });

  it("swaps in a replaced law where it was, leaving the rest", () => {
    const saved = withSaved([law("a"), law("b", { kind: "code" })], law("a", { url: "https://example.gov/new" }));

    expect(saved.map((each) => [each.id, each.url])).toEqual([
      ["a", "https://example.gov/new"],
      ["b", "https://example.gov/b"],
    ]);
  });

  it("drops only the removed law", () => {
    expect(without([law("a"), law("b")], "a").map((each) => each.id)).toEqual(["b"]);
  });
});

describe("which links the list accepts and shows as links", () => {
  it("takes a web address, trimmed, and refuses a blank or any other scheme", () => {
    expect(linkError(" https://example.gov/charter ")).toBeNull();
    expect(linkError("")).not.toBeNull();
    expect(linkError("javascript:alert(1)")).not.toBeNull();
  });

  it("links only a web address", () => {
    expect(isWebLink("https://example.gov/charter")).toBe(true);
    expect(isWebLink("javascript:alert(1)")).toBe(false);
  });
});
