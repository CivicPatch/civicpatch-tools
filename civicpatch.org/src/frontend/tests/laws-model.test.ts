import { describe, expect, it } from "vitest";

import {
  isWebLink,
  lawKindsFor,
  linkChange,
  lawSlots,
  lawStatus,
  linkError,
  textDescription,
  textLine,
  textOf,
  withSaved,
  without,
} from "../pages/jurisdictions-page/governing-law/laws-model.js";
import type { LawRead, SavedLaw } from "../schemas/governing-law.js";
import type { Document } from "../schemas/documents.js";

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

const read = (overrides: Partial<LawRead> = {}): LawRead => ({
  law_id: "a",
  last_read_at: "2026-12-09T15:00:00Z",
  parts: 0,
  failure: null,
  failing_runs: 0,
  ...overrides,
});

const text = (id: string, lawId: string | null, createdAt: string): Document => ({
  id,
  jurisdiction_ocdid: "ocd-jurisdiction/country:us/state:vt/place:stowe/government",
  title: "Stowe town charter",
  kind: "charter",
  obtained_how: "emailed",
  law_id: lawId,
  created_at: createdAt,
});

describe("the slots", () => {
  it("has one per kind a place keeps, each its law or none", () => {
    const slots = lawSlots([law("a", { kind: "code" })], lawKindsFor("ocd-jurisdiction/country:us/state:vt/place:stowe/government"));

    expect(slots.map((slot) => [slot.kind, slot.law?.id ?? null])).toEqual([
      ["charter", null],
      ["code", "a"],
      ["optional_plan", null],
      ["ballot_measure", null],
    ]);
  });

  it("are a state's constitution and statutes on a state's page", () => {
    const slots = lawSlots([law("s", { kind: "statute" })], lawKindsFor("ocd-jurisdiction/country:us/state:vt/government"));

    expect(slots.map((slot) => [slot.kind, slot.law?.id ?? null])).toEqual([
      ["constitution", null],
      ["statute", "s"],
    ]);
  });

  it("still show a saved law of a kind the level has no slot for", () => {
    const slots = lawSlots([law("c", { kind: "constitution" })], lawKindsFor("ocd-jurisdiction/country:us/state:vt/place:stowe/government"));

    expect(slots.map((slot) => slot.kind)).toContain("constitution");
  });
});

describe("the laws list after a save", () => {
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
});

describe("a removed law", () => {
  it("leaves the list", () => {
    expect(without([law("a"), law("b")], "a").map((each) => each.id)).toEqual(["b"]);
  });
});

describe("a new link", () => {
  it("keeps the saved law's name, citation and source", () => {
    const saved = { ...law("a"), name: "City Charter", citation: "Charter", source_url: "https://city.gov/laws" };

    expect(linkChange("charter", saved, "https://new.example.gov")).toEqual({
      kind: "charter",
      url: "https://new.example.gov",
      name: "City Charter",
      citation: "Charter",
      source_url: "https://city.gov/laws",
    });
  });

  it("is just the link on an empty slot", () => {
    expect(linkChange("charter", null, "https://new.example.gov")).toEqual({ kind: "charter", url: "https://new.example.gov" });
  });
});

describe("a row's status line", () => {
  it("says when it was read, and its parts", () => {
    expect(lawStatus(read({ parts: 32 }), null)).toEqual({ text: "read 9 dec 2026, 32 parts", short: false });
    expect(lawStatus(read({ parts: 1 }), null).text).toBe("read 9 dec 2026, 1 part");
    expect(lawStatus(read(), null).text).toBe("read 9 dec 2026");
  });

  it("says a failure and the runs in a row, in red", () => {
    expect(lawStatus(read({ failure: "refused", failing_runs: 3 }), null)).toEqual({ text: "refused us, 3 runs", short: true });
    expect(lawStatus(read({ failure: "failed", failing_runs: 1 }), null).text).toBe("fetch failed, 1 run");
    expect(lawStatus(read({ failure: "failed", failing_runs: 0 }), null).text).toBe("fetch failed");
  });

  it("says a law no run has read is not read yet", () => {
    expect(lawStatus(null, null).text).toBe("not read yet");
    expect(lawStatus(read({ last_read_at: null }), null).text).toBe("not read yet");
  });

  it("says an uploaded text over anything a run said", () => {
    const uploaded = text("d", "a", "2026-12-11T10:00:00Z");

    expect(lawStatus(read({ failure: "refused", failing_runs: 3 }), uploaded)).toEqual({
      text: "text uploaded 11 dec 2026",
      short: false,
    });
  });
});

describe("a law's text", () => {
  it("is the newest document linked to it, the list being newest first", () => {
    const documents = [text("roster", null, "2026-12-11T00:00:00Z"), text("newer", "a", "2026-12-10T00:00:00Z"), text("older", "a", "2026-12-01T00:00:00Z")];

    expect(textOf(documents, "a")?.id).toBe("newer");
    expect(textOf(documents, "b")).toBeNull();
  });

  it("reads as its title, day and how it was got", () => {
    expect(textLine(text("d", "a", "2026-12-11T10:00:00Z"))).toBe("Stowe town charter, 11 dec 2026, emailed");
  });

  it("is sent as the law's whole text, named for the law or its kind", () => {
    expect(textDescription(law("a", { name: "Stowe Charter" }), "downloaded")).toEqual({
      title: "Stowe Charter",
      kind: "charter",
      obtained_how: "downloaded",
      law_id: "a",
    });
    expect(textDescription(law("a", { kind: "code" }), "mailed").title).toBe("Code library");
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
