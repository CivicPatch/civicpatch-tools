import { describe, it, expect } from "vitest";
import {
  REGIONS,
  checkedShare,
  isTracked,
  lastScrapedLabel,
  neverChecked,
  regions,
} from "../pages/home-page/state-regions-model.js";

const tier = (known: number) => ({ known, status_counts: {} });

const state = (known: number, fresh: number, stale: number, lastCollectedAt: string | null = null) => ({
  civicpatch: {
    cutoff: null,
    last_collected_at: lastCollectedAt,
    localities: { known },
    status_counts: { fresh, stale },
    needs_review: 0,
    municipalities: tier(known - 1),
    counties: tier(1),
  },
});

const stateFor = (code: string, statesData: Parameters<typeof regions>[0]) =>
  regions(statesData)
    .flatMap((region) => region.states)
    .find((row) => row.code === code)!;

describe("regions", () => {
  it("places every state and DC in exactly one region", () => {
    const codes = REGIONS.flatMap((region) => [...region.codes]);
    expect(codes).toHaveLength(51);
    expect(new Set(codes).size).toBe(51);
  });

  it("lists each region's states by name", () => {
    const west = regions({}).find((region) => region.name === "west")!;
    const names = west.states.map((row) => row.name);
    expect(names).toEqual([...names].sort((a, b) => a.localeCompare(b)));
  });

  it("treats a state with no data as untracked", () => {
    expect(isTracked(stateFor("wy", {}))).toBe(false);
  });
});

describe("a tracked state's numbers", () => {
  const oregon = () => stateFor("or", { or: state(10, 3, 2) });

  it("counts fresh and stale places as checked", () => {
    expect(checkedShare(oregon())).toBe("50%");
  });

  it("counts the rest as never checked", () => {
    expect(neverChecked(oregon())).toBe(5);
  });
});

describe("a tracked state's popover", () => {
  it("splits its places into localities and counties", () => {
    const oregon = stateFor("or", { or: state(10, 3, 2) });
    expect([oregon.localities, oregon.counties]).toEqual([9, 1]);
  });

  it("says never for a state with no scrape", () => {
    expect(lastScrapedLabel(stateFor("or", { or: state(10, 0, 0) }))).toBe("never");
  });

  it("shows the date of the state's latest scrape", () => {
    const oregon = stateFor("or", { or: state(10, 3, 2, "2026-11-28T12:00:00+00:00") });
    expect(lastScrapedLabel(oregon)).toContain("2026");
  });
});
