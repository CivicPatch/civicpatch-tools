import { describe, expect, it } from "vitest";
import {
  countsByDay,
  monthWeeks,
  railMonths,
  shadePercent,
  type RunCalendarDay,
} from "../pages/changeset-summaries-page/month-model.ts";
import {
  calendarHref,
  parseCalendarParams,
} from "../pages/changeset-summaries-page/url-params.ts";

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
  const day = (date: string, kind: RunCalendarDay["kind"], runs: number): RunCalendarDay => ({
    day: date,
    kind,
    runs,
  });

  it("puts each pipeline's runs under its day, zero for the rest", () => {
    const counts = countsByDay([
      day("2026-11-03", "people_collector", 2),
      day("2026-11-03", "governing_law_collector", 1),
    ]);
    expect(counts.get("2026-11-03")).toEqual({
      people_collector: 2,
      governing_law_collector: 1,
      organizations_collector: 0,
    });
  });
});

describe("shadePercent", () => {
  it("stops growing past the cap, so one huge day does not wash out the rest", () => {
    expect(shadePercent(1000)).toBe(shadePercent(30));
    expect(shadePercent(1)).toBeLessThan(shadePercent(10));
  });
});

describe("railMonths", () => {
  it("runs from last month to this month", () => {
    expect(railMonths(TODAY, [])).toEqual(["2026-10", "2026-11"]);
  });

  it("runs on to the latest coming election", () => {
    expect(railMonths(TODAY, ["2027-03-09", "2026-11-03"]).at(-1)).toBe("2027-03");
  });
});

describe("calendar URL", () => {
  it("defaults to this month, no day open", () => {
    expect(parseCalendarParams("", TODAY)).toEqual({ month: "2026-11", day: null });
  });

  it("drops a day outside the month it names", () => {
    expect(parseCalendarParams("?month=2026-10&day=2026-11-03", TODAY).day).toBeNull();
  });

  it("ignores a malformed month", () => {
    expect(parseCalendarParams("?month=2026-13", TODAY)).toEqual({
      month: "2026-11",
      day: null,
    });
  });

  it("round-trips, leaving out what is the default", () => {
    const params = { month: "2026-10", day: "2026-10-05" };
    const href = calendarHref(params, TODAY);
    expect(parseCalendarParams(href.slice(href.indexOf("?")), TODAY)).toEqual(params);
    expect(calendarHref({ month: "2026-11", day: null }, TODAY)).toBe(
      "/calendar",
    );
  });
});
