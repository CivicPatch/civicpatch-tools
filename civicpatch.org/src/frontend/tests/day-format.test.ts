import { describe, it, expect } from "vitest";
import { formatDay, formatDayRange, isDay, utcDay } from "../utils/day-format.js";

describe("formatDay", () => {
  it("writes days lowercase with no dashes", () => {
    expect(formatDay("2024-12-02")).toBe("2 dec 2024");
    expect(formatDay("2023-09-05")).toBe("5 sep 2023");
  });

  it("writes a source's month as month and year", () => {
    expect(formatDay("2024-01")).toBe("jan 2024");
  });

  it("shows a source's other wording as written", () => {
    expect(formatDay("2024")).toBe("2024");
    expect(formatDay("January 2021")).toBe("January 2021");
  });
});

describe("formatDayRange", () => {
  it("joins both ends, or says which one is missing", () => {
    expect(formatDayRange("2021-01-04", "2025-01-06")).toBe("4 jan 2021 to 6 jan 2025");
    expect(formatDayRange("2024-11-05", null)).toBe("from 5 nov 2024");
    expect(formatDayRange(null, "2025-01-06")).toBe("until 6 jan 2025");
    expect(formatDayRange(null, null)).toBe("");
  });
});

describe("isDay", () => {
  it("accepts a calendar day only", () => {
    expect(isDay("2024-12-02")).toBe(true);
    expect(isDay("2024-13-02")).toBe(false);
    expect(isDay("2024-01")).toBe(false);
    expect(isDay(null)).toBe(false);
  });
});

describe("utcDay", () => {
  it("is the UTC day, not the local one", () => {
    expect(utcDay(new Date("2026-12-08T01:30:00Z"))).toBe("2026-12-08");
    expect(utcDay(new Date("2026-12-07T23:59:59Z"))).toBe("2026-12-07");
  });
});
