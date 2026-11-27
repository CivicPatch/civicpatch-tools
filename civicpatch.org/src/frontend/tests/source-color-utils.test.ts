import { describe, it, expect } from "vitest";
import { sourceHue, sourceKey } from "../utils/source-color-utils.js";

describe("sourceKey", () => {
  it("drops protocol, www and trailing slashes", () => {
    expect(sourceKey("https://www.seattle.gov/council/")).toBe("seattle.gov/council");
  });
});

describe("sourceHue", () => {
  it("gives the same hue for the same source, whatever its spelling", () => {
    expect(sourceHue("https://www.seattle.gov/council/")).toBe(sourceHue("http://seattle.gov/council"));
  });

  it("returns one of eight hues in degrees", () => {
    const hue = sourceHue("https://example.gov/minutes");
    expect(hue % 45).toBe(0);
    expect(hue).toBeGreaterThanOrEqual(0);
    expect(hue).toBeLessThan(360);
  });
});
