import { describe, expect, it } from "vitest";

import { THEME_MODE, otherThemeMode, resolveThemeMode } from "../utils/theme.js";

describe("resolveThemeMode", () => {
  it("keeps a saved light or dark over the system setting", () => {
    expect(resolveThemeMode(THEME_MODE.LIGHT, THEME_MODE.DARK)).toBe(THEME_MODE.LIGHT);
    expect(resolveThemeMode(THEME_MODE.DARK, THEME_MODE.LIGHT)).toBe(THEME_MODE.DARK);
  });

  it("follows the system when nothing is saved", () => {
    expect(resolveThemeMode(null, THEME_MODE.DARK)).toBe(THEME_MODE.DARK);
  });

  it("follows the system when the saved value is no mode, as an old palette id is", () => {
    expect(resolveThemeMode("nord-dark", THEME_MODE.LIGHT)).toBe(THEME_MODE.LIGHT);
  });
});

describe("otherThemeMode", () => {
  it("swaps light and dark", () => {
    expect(otherThemeMode(THEME_MODE.LIGHT)).toBe(THEME_MODE.DARK);
    expect(otherThemeMode(THEME_MODE.DARK)).toBe(THEME_MODE.LIGHT);
  });
});
