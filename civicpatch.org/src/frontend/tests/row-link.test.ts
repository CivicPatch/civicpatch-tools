import { describe, it, expect } from "vitest";
import { clickLandsOnControl } from "../utils/row-link.js";

describe("clickLandsOnControl", () => {
  it("is false for a click on a plain cell", () => {
    expect(clickLandsOnControl(["TD"])).toBe(false);
  });

  it("is false for text inside a cell", () => {
    expect(clickLandsOnControl(["SPAN", "TD"])).toBe(false);
  });

  it("is true for a checkbox", () => {
    expect(clickLandsOnControl(["INPUT", "LABEL", "TD"])).toBe(true);
  });

  it("is true for an icon inside a button", () => {
    expect(clickLandsOnControl(["I", "BUTTON", "TD"])).toBe(true);
  });

  it("is true for the row's own link", () => {
    expect(clickLandsOnControl(["A", "TD"])).toBe(true);
  });
});
