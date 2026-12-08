import { describe, it, expect } from "vitest";
import { asOfHref, clampAsOf, linkedAsOf } from "../pages/jurisdictions-page/as-of-url.js";

const FIRST = "2023-02-14";
const TODAY = "2026-12-07";

describe("linkedAsOf", () => {
  it("keeps a linked past day before the history bounds it", () => {
    expect(linkedAsOf("2020-01-01", TODAY)).toBe("2020-01-01");
  });

  it("reads a future, malformed or missing day as today", () => {
    expect(linkedAsOf("2030-01-01", TODAY)).toBe(TODAY);
    expect(linkedAsOf("2024-02-30x", TODAY)).toBe(TODAY);
    expect(linkedAsOf("", TODAY)).toBe(TODAY);
  });
});

describe("clampAsOf", () => {
  it("keeps a day between the first check and today", () => {
    expect(clampAsOf("2024-12-02", FIRST, TODAY)).toBe("2024-12-02");
  });

  it("moves a day before our records to the first check", () => {
    expect(clampAsOf("2020-01-01", FIRST, TODAY)).toBe(FIRST);
  });

  it("reads a future, malformed or missing day as today", () => {
    expect(clampAsOf("2030-01-01", FIRST, TODAY)).toBe(TODAY);
    expect(clampAsOf("yesterday", FIRST, TODAY)).toBe(TODAY);
    expect(clampAsOf("", FIRST, TODAY)).toBe(TODAY);
  });

  it("has only today when nobody was ever listed", () => {
    expect(clampAsOf("2024-12-02", null, TODAY)).toBe(TODAY);
  });
});

describe("asOfHref", () => {
  it("links a past day and leaves today's link plain", () => {
    expect(asOfHref("/ocd-jurisdiction/x", "2024-12-02", TODAY)).toBe("/ocd-jurisdiction/x?as_of=2024-12-02");
    expect(asOfHref("/ocd-jurisdiction/x", TODAY, TODAY)).toBe("/ocd-jurisdiction/x");
  });
});
