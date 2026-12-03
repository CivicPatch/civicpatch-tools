import { describe, it, expect } from "vitest";
import { rosterLede } from "../pages/jurisdictions-page/jurisdiction-lede.js";

describe("rosterLede", () => {
  it("says so when nothing is published", () => {
    expect(rosterLede("Springfield", 0, [])).toBe("Nobody has published a roster for Springfield yet.");
  });
});
