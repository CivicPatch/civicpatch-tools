import { html } from "lit-html";
import { component, useState } from "haunted";
import { setUsername } from "../../api.js";
import { usernameError } from "../../components/username-utils.js";
import { SectionNav, settingsSection } from "../../components/section-nav/index.js";
import "../../components/panel/panel.css";
import { pane } from "../../components/panel/pane.js";
import "./settings-page.css";

type User = {
  authenticated: boolean;
  username: string | null;
  permissions?: { can_write_config?: boolean };
};

function SettingsPage({ user }: { user: string }) {
  let userData: User = { authenticated: false, username: null };
  try {
    userData = user ? JSON.parse(user) : userData;
  } catch (_e) {
    /* fall through with default */
  }

  const [value, setValue] = useState(userData.username || "");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const onSubmit = async (e: Event) => {
    e.preventDefault();
    const validationError = usernameError(value);
    if (validationError) {
      setError(validationError);
      return;
    }
    setError(null);
    setSaving(true);
    try {
      await setUsername(value.trim());
      window.location.href = "/";
    } catch (err: unknown) {
      const e = err as { message?: string };
      setError(e.message || "Failed to save");
      setSaving(false);
    }
  };

  return html`
    <main class="settings-page page-content" data-layout="mux">
      <div class="sectioned">
        ${SectionNav("settings", settingsSection(userData.permissions ?? {}), "/settings")}
        <div class="secbody">
          <div class="page-head">
            <h1 class="page-head__title">Settings</h1>
          </div>
          ${pane(
            html`<b>username</b>`,
            null,
            html`
              <form class="settings-page__form" @submit=${onSubmit}>
              <label class="settings-page__label" for="username">Username</label>
              <input
                class="settings-page__input"
                id="username"
                type="text"
                .value=${value}
                @input=${(e: Event) => setValue((e.target as HTMLInputElement).value)}
                maxlength="50"
                pattern="[A-Za-z0-9._-]+"
                title="Letters, numbers, '.', '_', and '-' only"
                required
              />
              ${error
                ? html`<div class="settings-page__error" role="alert">${error}</div>`
                : ""}
              <button
                class="settings-page__submit"
                type="submit"
                ?disabled=${saving || !!usernameError(value)}
              >
                ${saving ? "Saving…" : "Save"}
              </button>
            </form>`,
          )}
        </div>
      </div>
    </main>
  `;
}

customElements.define(
  "settings-page",
  component(SettingsPage as never, {
    useShadowDOM: false,
    observedAttributes: ["user"],
  }),
);
