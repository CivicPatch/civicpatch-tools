import { describe, it, expect } from "vitest";
import { rosterLede } from "../pages/jurisdictions-page/jurisdiction-lede.js";

describe("rosterLede", () => {
  it("names every organization on the roster", () => {
    expect(rosterLede("Springfield", 7, ["City Council", "Office of the Mayor"])).toBe(
      "Springfield's published roster lists 7 people in 2 organizations: City Council, Office of the Mayor.",
    );
  });

  it("speaks of one person and one organization in the singular", () => {
    expect(rosterLede("Springfield", 1, ["Office of the Mayor"])).toBe(
      "Springfield's published roster lists 1 person in 1 organization: Office of the Mayor.",
    );
  });

  it("says so when nothing is published", () => {
    expect(rosterLede("Springfield", 0, [])).toBe("Nobody has published a roster for Springfield yet.");
  });
});
