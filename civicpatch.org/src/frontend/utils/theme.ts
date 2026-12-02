export const THEME_MODE = {
  LIGHT: "light",
  DARK: "dark",
} as const;
export type ThemeMode = typeof THEME_MODE[keyof typeof THEME_MODE];

// base.html sets `<html data-theme>` before first paint, from the system's light or dark setting.
export function currentThemeMode(): ThemeMode {
  return document.documentElement.dataset.theme === THEME_MODE.DARK ? THEME_MODE.DARK : THEME_MODE.LIGHT;
}
