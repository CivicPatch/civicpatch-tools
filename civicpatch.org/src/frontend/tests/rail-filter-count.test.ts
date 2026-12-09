import { describe, it, expect } from "vitest";
import type { TemplateResult } from "lit";
import { RailFilterCheck } from "../components/section-nav/index.js";

const countShown = (count?: number) => {
  const filter = RailFilterCheck("t", { label: "x", count, checked: false, onChange: () => {} });
  return filter.values.some((value) => (value as TemplateResult)?.strings?.join("").includes("rail-filters__count"));
};

describe("RailFilterCheck", () => {
  it("shows a count of zero", () => {
    expect(countShown(0)).toBe(true);
  });

  it("shows no count when none is given", () => {
    expect(countShown(undefined)).toBe(false);
  });
});
