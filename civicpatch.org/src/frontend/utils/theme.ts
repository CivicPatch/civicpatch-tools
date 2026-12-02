export const THEME_MODE = {
  LIGHT: "light",
  DARK: "dark",
} as const;
export type ThemeMode = typeof THEME_MODE[keyof typeof THEME_MODE];

// base.html sets `<html data-theme>` before first paint, from the saved choice, else the system's setting.
export function currentThemeMode(): ThemeMode {
  return document.documentElement.dataset.theme === THEME_MODE.DARK ? THEME_MODE.DARK : THEME_MODE.LIGHT;
}

// base.html's pre-paint script applies the same rule; keep the two in step.
export function resolveThemeMode(saved: string | null, system: ThemeMode): ThemeMode {
  return saved === THEME_MODE.LIGHT || saved === THEME_MODE.DARK ? saved : system;
}

export function otherThemeMode(mode: ThemeMode): ThemeMode {
  return mode === THEME_MODE.DARK ? THEME_MODE.LIGHT : THEME_MODE.DARK;
}
