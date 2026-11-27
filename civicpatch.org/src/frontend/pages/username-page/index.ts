import { html } from "lit-html";
import type { TemplateResult } from "lit-html";
import { component, useState } from "haunted";
import { setUsername } from "../../api.js";
import { usernameError } from "../../components/username-utils.js";
import "../../components/panel/panel.css";
import "./username-page.css";
import { pane } from "../../components/panel/pane.js";

function UsernamePage(): TemplateResult {
  const [value, setValue] = useState("");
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
    ${pane(
      html`<b>one more step</b>`,
      null,
      html`<p class="username-page__hint">Pick a username before you continue.</p>
      <form class="username-page__form" @submit=${onSubmit}>
        <label for="username-page-input">Username</label>
        <input
          id="username-page-input"
          type="text"
          autocomplete="username"
          maxlength="50"
          pattern="[A-Za-z0-9._-]+"
          title="Letters, numbers, '.', '_', and '-' only"
          required
          autofocus
          .value=${value}
          @input=${(e: Event) => setValue((e.target as HTMLInputElement).value)}
        />
        <p class="username-page__hint">Letters, numbers, ".", "_", and "-" only.</p>
        ${error
          ? html`<p role="alert" class="username-page__error">${error}</p>`
          : ""}
        <button type="submit" ?disabled=${saving || !!usernameError(value)}>
          ${saving ? "Saving…" : "Continue"}
        </button>
      </form>`,
      undefined,
      undefined,
      "username-page",
    )}
  `;
}

customElements.define(
  "username-page",
  component(UsernamePage, { useShadowDOM: false }),
);
