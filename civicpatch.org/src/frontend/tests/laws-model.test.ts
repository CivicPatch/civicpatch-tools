import { describe, expect, it } from "vitest";

import { isWebLink, linkError, sourceOf, urlOrNull, withAdded, withChanged, without } from "../pages/jurisdictions-page/governing-law/laws-model.js";
import type { SavedLaw } from "../schemas/governing-law.js";

const law = (id: string, overrides: Partial<SavedLaw> = {}): SavedLaw => ({
  id,
  jurisdiction_ocdid: "ocd-jurisdiction/country:us/state:vt/place:stowe/government",
  kind: "charter",
  url: `https://example.gov/${id}`,
  listed_by: null,
  listed_by_url: null,
  as_of: null,
  added_by_user_id: "user-1",
  ...overrides,
});

describe("the laws list after a write", () => {
  it("ends with an added law", () => {
    expect(withAdded([law("a")], law("b")).map((each) => each.id)).toEqual(["a", "b"]);
  });

  it("swaps in a changed law where it was, leaving the rest", () => {
    const changed = withChanged([law("a"), law("b")], law("a", { kind: "code" }));

    expect(changed.map((each) => [each.id, each.kind])).toEqual([
      ["a", "code"],
      ["b", "charter"],
    ]);
  });

  it("drops only the removed law", () => {
    expect(without([law("a"), law("b")], "a").map((each) => each.id)).toEqual(["b"]);
  });
});

describe("a law's source", () => {
  it("names the list that holds it, or says a person added it", () => {
    expect(sourceOf(law("a", { listed_by: "CA DIR compliant charter cities", added_by_user_id: null }))).toBe(
      "listed by CA DIR compliant charter cities",
    );
    expect(sourceOf(law("a"))).toBe("added by hand");
  });
});

describe("the add form's link", () => {
  it("is null when blank and trimmed otherwise", () => {
    expect(urlOrNull("  ")).toBeNull();
    expect(urlOrNull(" https://example.gov/charter ")).toBe("https://example.gov/charter");
  });
});

describe("which links the list accepts and shows as links", () => {
  it("takes a blank link or a web address, and refuses any other scheme", () => {
    expect(linkError("")).toBeNull();
    expect(linkError("https://example.gov/charter")).toBeNull();
    expect(linkError("javascript:alert(1)")).not.toBeNull();
  });

  it("links only a web address", () => {
    expect(isWebLink("https://example.gov/charter")).toBe(true);
    expect(isWebLink("javascript:alert(1)")).toBe(false);
    expect(isWebLink(null)).toBe(false);
  });
});
