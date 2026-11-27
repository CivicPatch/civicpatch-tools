import { describe, it, expect } from "vitest";
import { activityRowClass } from "../components/activity-row/activity-row.js";

describe("activityRowClass", () => {
  it("is the bare row with no tone", () => {
    expect(activityRowClass([])).toBe("activity-row");
  });

  it("adds a modifier per tone", () => {
    expect(activityRowClass(["system", "fresh"])).toBe(
      "activity-row activity-row--system activity-row--fresh",
    );
  });
});
