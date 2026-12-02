// Defined by navbar.js's import, which every page entry loads, so the signed-out navbar
// partial can place the tag too.

import { component, useState } from "haunted";
import { html } from "lit-html";
import { STORAGE_KEYS } from "../../utils/storage-keys.js";
import { THEME_MODE, currentThemeMode, otherThemeMode, type ThemeMode } from "../../utils/theme.js";

function ThemeToggle() {
  const [mode, setMode] = useState<ThemeMode>(currentThemeMode());
  const next = otherThemeMode(mode);
  const handleToggle = () => {
    document.documentElement.dataset.theme = next;
    localStorage.setItem(STORAGE_KEYS.THEME_MODE, next);
    setMode(next);
  };
  // The label names the mode a press switches to.
  return html`<button
    type="button"
    class="nav-theme-toggle"
    aria-label="Switch to ${next} mode"
    title="Switch to ${next} mode"
    @click=${handleToggle}
  >
    ${next === THEME_MODE.DARK
      ? html`<i class="fa-solid fa-moon" aria-hidden="true"></i>`
      : html`<i class="fa-solid fa-sun" aria-hidden="true"></i>`}
  </button>`;
}

customElements.define(
  "civ-theme-toggle",
  component(ThemeToggle as unknown as () => unknown, { useShadowDOM: false }),
);
