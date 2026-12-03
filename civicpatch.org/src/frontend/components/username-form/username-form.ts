import { html } from "lit-html";
import { component, useEffect, useState } from "haunted";
import { setUsername } from "../../api.js";
import { useAuth } from "../../hooks/useAuth.js";
import { usernameError } from "../username-utils.js";
import "./username-form.css";

const SAVED_MESSAGE = "Saved.";

function UsernameForm() {
  const { user } = useAuth();
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    setValue(user?.username || "");
  }, [user?.username]);

  const onInput = (e: Event) => {
    setValue((e.target as HTMLInputElement).value);
    setSaved(false);
  };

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
      setSaved(true);
    } catch (err: unknown) {
      const e = err as { message?: string };
      setError(e.message || "Failed to save");
    }
    setSaving(false);
  };

  return html`
    <form class="username-form" @submit=${onSubmit}>
      <label class="username-form__label" for="username">Username</label>
      <input
        class="username-form__input"
        id="username"
        type="text"
        .value=${value}
        @input=${onInput}
        maxlength="50"
        pattern="[A-Za-z0-9._-]+"
        title="Letters, numbers, '.', '_', and '-' only"
        required
      />
      ${error ? html`<div class="username-form__error" role="alert">${error}</div>` : ""}
      <p class="username-form__saved" role="status" aria-live="polite">${saved ? SAVED_MESSAGE : ""}</p>
      <button
        class="username-form__submit"
        type="submit"
        ?disabled=${saving || !!usernameError(value)}
      >
        ${saving ? "Saving…" : "Save"}
      </button>
    </form>
  `;
}

customElements.define("username-form", component(UsernameForm, { useShadowDOM: false }));
