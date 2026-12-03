import { describe, expect, it } from "vitest";
import {
  countsByDay,
  monthWeeks,
  railMonths,
  shadePercent,
  type CalendarDay,
} from "../pages/changeset-summaries-page/month-model.ts";
import {
  calendarHref,
  parseCalendarParams,
} from "../pages/changeset-summaries-page/url-params.ts";
import {
  waitingRows,
  type StateRollup,
} from "../pages/changeset-summaries-page/waiting-by-state.ts";

const TODAY = "2026-11-18";

describe("monthWeeks", () => {
  it("starts on the Monday on or before the 1st and ends on the Sunday on or after the last", () => {
    // 1 November 2026 is a Sunday; 30 November a Monday.
    const weeks = monthWeeks("2026-11");
    expect(weeks[0][0]).toBe("2026-10-26");
    expect(weeks[0][6]).toBe("2026-11-01");
    expect(weeks.at(-1)?.[0]).toBe("2026-11-30");
    expect(weeks.at(-1)?.[6]).toBe("2026-12-06");
    expect(weeks).toHaveLength(6);
  });

  it("has no padding week when the month starts on a Monday", () => {
    expect(monthWeeks("2026-06")[0][0]).toBe("2026-06-01");
  });
});

describe("countsByDay", () => {
  const day = (state: string, date: string, published: number): CalendarDay => ({
    state,
    day: date,
    published,
    to_review: 1,
    dismissed: 0,
    scrapes: 0,
    imports: 0,
  });

  it("adds every state's counts for a day", () => {
    const counts = countsByDay([day("wa", "2026-11-03", 2), day("nj", "2026-11-03", 1)], null);
    expect(counts.get("2026-11-03")).toEqual({ published: 3, to_review: 2, dismissed: 0 });
  });

  it("keeps only the picked state", () => {
    const counts = countsByDay([day("wa", "2026-11-03", 2), day("nj", "2026-11-03", 1)], "nj");
    expect(counts.get("2026-11-03")?.published).toBe(1);
  });
});

describe("shadePercent", () => {
  it("stops growing past the cap, so one huge day does not wash out the rest", () => {
    expect(shadePercent(1000)).toBe(shadePercent(30));
    expect(shadePercent(1)).toBeLessThan(shadePercent(10));
  });
});

describe("railMonths", () => {
  it("runs the year up to this month", () => {
    const months = railMonths(TODAY, []);
    expect(months[0]).toBe("2025-12");
    expect(months.at(-1)).toBe("2026-11");
  });

  it("runs on to the latest coming election", () => {
    expect(railMonths(TODAY, ["2027-03-09", "2026-11-03"]).at(-1)).toBe("2027-03");
  });
});

describe("calendar URL", () => {
  it("defaults to this month, every state, no day open", () => {
    expect(parseCalendarParams("", TODAY)).toEqual({ month: "2026-11", state: null, day: null });
  });

  it("drops a day outside the month it names", () => {
    expect(parseCalendarParams("?month=2026-10&day=2026-11-03", TODAY).day).toBeNull();
  });

  it("ignores a malformed month or state", () => {
    expect(parseCalendarParams("?month=2026-13&state=WAS", TODAY)).toEqual({
      month: "2026-11",
      state: null,
      day: null,
    });
  });

  it("round-trips, leaving out what is the default", () => {
    const params = { month: "2026-10", state: "wa", day: "2026-10-05" };
    const href = calendarHref(params, TODAY);
    expect(parseCalendarParams(href.slice(href.indexOf("?")), TODAY)).toEqual(params);
    expect(calendarHref({ month: "2026-11", state: null, day: null }, TODAY)).toBe(
      "/activities/calendar",
    );
  });
});

describe("waitingRows", () => {
  const row = (state: string, to_review: number, oldest_days: number, roster_edits = 0): StateRollup => ({
    state,
    running: 0,
    to_review,
    oldest_days,
    published: 0,
    dismissed: 0,
    failed_runs: 0,
    roster_edits,
    last_run_at: null,
  });

  it("puts the oldest wait first and leaves out states with nothing to say", () => {
    const rows = waitingRows([row("wa", 5, 2), row("nj", 1, 9), row("tx", 0, 0), row("ma", 0, 0, 3)]);
    expect(rows.map((r) => r.state)).toEqual(["nj", "wa", "ma"]);
  });
});
