import { html, nothing, type TemplateResult } from "lit-html";
import { renderSegmented } from "../../components/segmented/segmented.js";
import { AGENT_SCOPE, FULL_SCOPE, type ApiKeyScope } from "./api-key-tables.js";
import { exportLine, type AgentSetup, type SetupField } from "./api-key-commands.js";
import type { ApiKeysState } from "./use-api-keys.js";

// Mirrors MAX_LABEL_LENGTH in schemas/api_keys.py.
const MAX_LABEL_LENGTH = 100;

const SCOPES: ApiKeyScope[] = [AGENT_SCOPE, FULL_SCOPE];

export type Copier = {
  copied: string | null;
  onCopy: (field: SetupField) => void;
};

// The value hugs its text; "copy" sits by its label, not at the far edge.
export function renderField(field: SetupField, copier: Copier) {
  return html`<div class="connect-field">
    <div class="connect-field__head">
      <span>${field.label}</span>
      <button type="button" class="connect-field__copy" @click=${() => copier.onCopy(field)}>
        ${copier.copied === field.label ? "copied" : "copy"}
      </button>
    </div>
    <pre class="connect-field__value">${field.value}</pre>
  </div>`;
}

export function renderKeyForm(keys: ApiKeysState) {
  return html`<form class="connect-key-form" @submit=${keys.create}>
      <input
        type="text"
        aria-label="Used for"
        placeholder="used for, e.g. laptop"
        maxlength=${MAX_LABEL_LENGTH}
        required
        .value=${keys.label}
        @input=${(e: Event) => keys.setLabel((e.target as HTMLInputElement).value)}
      />
      ${renderSegmented<ApiKeyScope>(
        "Access",
        SCOPES.map((scope) => ({ value: scope, label: scope })),
        keys.scope,
        keys.setScope,
      )}
      <button type="submit" class="btn-sm" ?disabled=${keys.creating || !keys.label.trim()}>
        Create key
      </button>
    </form>
    <p class="connect-hint">agent: MCP and roster comparisons. full: everything you can do.</p>
    ${keys.error ? html`<p class="connect-error">${keys.error}</p>` : nothing}`;
}

// Shown once: the key is stored hashed.
export function renderNewKey(key: string, copier: Copier) {
  return html`<p class="connect-hint"><b>Copy it now.</b> It cannot be shown again.</p>
    ${renderField({ label: "key", value: key }, copier)}
    ${renderField({ label: "shell profile", value: exportLine(key) }, copier)}`;
}

function renderSteps(steps: TemplateResult[]) {
  return html`<ol class="connect-steps">
    ${steps.map((step) => html`<li><div>${step}</div></li>`)}
  </ol>`;
}

/** An agent's setup as numbered steps; one that needs a key starts with making it. */
export function renderAgentSetup(setup: AgentSetup, keyStep: TemplateResult, copier: Copier) {
  const steps = setup.steps.map(
    (step) => html`<p>${step.text}</p>${step.fields.map((field) => renderField(field, copier))}`,
  );
  return html`<div class="pane__title"><b>${setup.agent}</b><span>${setup.note}</span></div>
    ${renderSteps(setup.needsKey ? [keyStep, ...steps] : steps)}`;
}
