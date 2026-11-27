// The palette ids the app ships, and the localStorage entry that selects one.
export const PALETTE_IDS = ["one-light", "nord-light", "nord-dark", "terminal"];

// useLocalStorage wraps values; the theme is stored with no expiry.
export const paletteEntry = (palette) => JSON.stringify({ __value: palette, __expiresAt: null });
