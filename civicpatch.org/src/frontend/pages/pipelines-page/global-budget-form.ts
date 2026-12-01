import { component, useState } from "haunted";
import { html } from "lit-html";

import { saveGlobalCap } from "../../api.js";
import { inputValue } from "../../components/fields/field-controls.js";
import { hostDispatch } from "../../utils/host-dispatch.js";
import { describeCaps, type GlobalPanel } from "./pipeline-settings.js";

export const SAVED_EVENT = "settings-saved";

type Host = HTMLElement & { panel: GlobalPanel };

function GlobalBudgetForm(host: Host) {
  const [cap, setCap] = useState(host.panel.monthly_cap_usd ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSave = async () => {
    setSaving(true);
    setError(null);
    try {
      await saveGlobalCap(cap.trim() === "" ? null : cap.trim());
      hostDispatch(host, SAVED_EVENT);
    } catch (cause) {
      setError(String(cause));
      setSaving(false);
    }
  };

  return html`
    <div class="cs-settings-form">
      <label class="cs-settings-form__field">
        <span class="cs-settings-form__label">Monthly cap</span>
        <span class="cs-settings-form__control">
          $
          <input
            type="number"
            min="0"
            step="0.01"
            placeholder="none"
            .value=${cap}
            @input=${(e: Event) => setCap(inputValue(e))}
          />
        </span>
      </label>
      <p class="cs-settings-form__hint">
        Every pipeline in every state together. A shared ceiling, not an allocation: each
        pipeline's own monthly cap in a state is what stops it emptying this one.
        ${describeCaps(host.panel)}. The caps may add up past this, which is normal.
      </p>
      ${error ? html`<p class="cs-settings-form__error">${error}</p>` : ""}
      <div class="cs-settings-form__actions">
        <button class="btn btn-sm" ?disabled=${saving} @click=${handleSave}>
          ${saving ? "Saving…" : "Save"}
        </button>
      </div>
    </div>
  `;
}

customElements.define(
  "civ-global-budget-form",
  component(GlobalBudgetForm as any, { useShadowDOM: false }),
);
