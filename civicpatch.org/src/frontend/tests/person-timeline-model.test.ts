import { describe, it, expect } from "vitest";
import {
  buildTimeline,
  byOrganization,
  roleAndLabel,
  onWebsiteFrom,
  TERM_NOT_STATED,
  termText,
} from "../pages/person-page/person-timeline-model.js";
import { period } from "./membership-period-fixture.js";

const TODAY = "2026-12-07";

const treasurer = period({ id: "t", post_label: "county treasurer", organization_name: "County Officers", opened_on: "2025-01-07" });
const secondTerm = period({ id: "c2", opened_on: "2023-10-02", closed_on: "2025-01-07", start_date: "2021-01-04", end_date: "2025-01-06" });
const firstTerm = period({ id: "c1", opened_on: "2023-02-14", closed_on: "2023-09-05" });
const partialTerm = period({ id: "p", opened_on: "2024-02-01", start_date: "2024-01", end_date: "2027" });
const endOnly = period({ id: "e", opened_on: "2024-02-01", end_date: "2027-01-04" });

describe("roleAndLabel", () => {
  it("is the post's role then the membership's own label", () => {
    expect(roleAndLabel(period({ role_label: "Commissioner", label: "Chair" }))).toBe("Commissioner, Chair");
    expect(roleAndLabel(period({ role_label: "Sheriff", label: null }))).toBe("Sheriff");
  });
});

describe("termText", () => {
  it("is the stated range, or says it is not stated", () => {
    expect(termText(secondTerm)).toBe("4 jan 2021 to 6 jan 2025");
    expect(termText(firstTerm)).toBe(TERM_NOT_STATED);
  });

  it("reads a partial or one-ended term as the source stated it", () => {
    expect(termText(partialTerm)).toBe("jan 2024 to 2027");
    expect(termText(endOnly)).toBe("until 4 jan 2027");
  });
});

describe("onWebsiteFrom", () => {
  it("marks the jurisdiction's first check", () => {
    expect(onWebsiteFrom(firstTerm, "2023-02-14")).toBe("14 feb 2023 (first check)");
    expect(onWebsiteFrom(secondTerm, "2023-02-14")).toBe("2 oct 2023");
  });
});

describe("buildTimeline", () => {
  const timeline = buildTimeline([treasurer, secondTerm, firstTerm], TODAY);

  it("runs from the earliest term or seen year to the year after today", () => {
    expect(timeline.years.map((year) => year.label)).toEqual(["2021", "2022", "2023", "2024", "2025", "2026", "2027"]);
    expect(timeline.years[0].left).toBe("0.00%");
    expect(timeline.years[6].left).toBe("100.00%");
  });

  it("draws an ongoing membership to today and a term only where one is stated", () => {
    const [ongoing, withTerm, withoutTerm] = timeline.rows;
    const end = Number.parseFloat(ongoing.seen.left) + Number.parseFloat(ongoing.seen.width);
    expect(end).toBeGreaterThan(98);
    expect(end).toBeLessThan(100);
    expect(withTerm.term?.left).toBe("0.14%");
    expect(withoutTerm.term).toBeNull();
  });

  it("says each membership's post, organization and dates in words", () => {
    expect(timeline.aria_label).toContain("county treasurer, County Officers: on the website from 7 jan 2025");
    expect(timeline.aria_label).toContain("on the website 2 oct 2023 to 7 jan 2025, term of office 4 jan 2021 to 6 jan 2025");
  });

  it("places no term bar for a partial term but still says it", () => {
    const partial = buildTimeline([partialTerm], TODAY);
    expect(partial.rows[0].term).toBeNull();
    expect(partial.aria_label).toContain("term of office jan 2024 to 2027");
  });
});

describe("byOrganization", () => {
  it("puts organizations with an ongoing membership first, memberships newest first", () => {
    const sections = byOrganization([firstTerm, treasurer, secondTerm]);

    expect(sections.map((section) => section.organization_name)).toEqual(["County Officers", "Board of County Commissioners"]);
    expect(sections[1].memberships.map((membership) => membership.id)).toEqual(["c2", "c1"]);
  });
});
