import { describe, it, expect } from "vitest";
import { dayLabel, groupByDay } from "../pages/activity-page/activity-days.js";
import { ActivityKind, type ActivityLine } from "../schemas/activity-line.js";

const NOW = new Date(2026, 11, 2, 18, 0);

const line = (id: string, ended: Date): ActivityLine => ({
  id,
  kind: ActivityKind.EDITS,
  summary: id,
  jurisdiction_ocdid: null,
  jurisdiction_name: null,
  jurisdiction_path: null,
  author_name: null,
  author_role: null,
  is_system: false,
  started_at: ended.toISOString(),
  ended_at: ended.toISOString(),
  pull_request_url: null,
  from_run_at: null,
  entries: [],
});

describe("dayLabel", () => {
  it("names today as today", () => {
    expect(dayLabel(new Date(2026, 11, 2, 9, 0), NOW)).toBe("today, 2 dec");
  });

  it("names another day by its weekday", () => {
    expect(dayLabel(new Date(2026, 10, 23, 16, 0), NOW)).toBe("mon, 23 nov");
  });
});

describe("groupByDay", () => {
  it("cuts the lines into days, keeping their order", () => {
    const days = groupByDay(
      [
        line("a", new Date(2026, 11, 2, 17, 12)),
        line("b", new Date(2026, 11, 2, 16, 59)),
        line("c", new Date(2026, 10, 23, 17, 14)),
      ],
      NOW,
    );

    expect(days.map((day) => [day.label, day.lines.map((each) => each.id)])).toEqual([
      ["today, 2 dec", ["a", "b"]],
      ["mon, 23 nov", ["c"]],
    ]);
  });

  it("has no days for no lines", () => {
    expect(groupByDay([], NOW)).toEqual([]);
  });
});
