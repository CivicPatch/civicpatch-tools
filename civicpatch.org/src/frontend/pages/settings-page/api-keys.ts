import { html } from "lit-html";
import { component, useState, useEffect } from "haunted";
import { fetchApiKeys, createApiKey, revokeApiKey } from "../../api.js";
import "../../components/action-btn/action-btn.css";
import "./connected-apps.js";
import { renderSegmented } from "../../components/segmented/segmented.js";
import { renderInlineDetail } from "../../components/inline-detail/inline-detail.js";
import { agentSetups, exportLine, type AgentSetup, type SetupField } from "./api-key-commands.js";
import {
  AGENT_SCOPE,
  FULL_SCOPE,
  renderActiveKeys,
  renderRevokedKeys,
  type ApiKey,
  type ApiKeyScope,
} from "./api-key-tables.js";

const SCOPE_LABELS: Record<ApiKeyScope, string> = {
  [AGENT_SCOPE]: "Agent: MCP and roster comparisons only",
  [FULL_SCOPE]: "Full: everything you can do",
};

// Mirrors MAX_LABEL_LENGTH in schemas/api_keys.py.
const MAX_LABEL_LENGTH = 100;

type CreatedKey = {
  api_key: string;
  scope: ApiKeyScope;
};

const COPIED_FOR_MS = 1500;

// The create response has no id; the stored suffix is the key's last four characters.
const KEY_SUFFIX_LENGTH = 4;

function renderCreateForm(
  label: string,
  scope: ApiKeyScope,
  creating: boolean,
  onLabel: (e: Event) => void,
  onScope: (scope: ApiKeyScope) => void,
  onSubmit: (e: Event) => void,
) {
  return html`
    <form class="api-keys__form" @submit=${onSubmit}>
      <label class="api-keys__form-field">
        What is it for?
        <input
          type="text"
          placeholder="Claude Code on laptop"
          maxlength=${MAX_LABEL_LENGTH}
          required
          .value=${label}
          @input=${onLabel}
        />
      </label>
      <div class="api-keys__form-field">
        Access
        ${renderSegmented(
          "Access",
          [AGENT_SCOPE, FULL_SCOPE].map((option) => ({ value: option, label: SCOPE_LABELS[option] })),
          scope,
          onScope,
        )}
      </div>
      <button
        type="submit"
        class="api-keys__create"
        ?disabled=${creating || !label.trim()}
      >
        Create key
      </button>
    </form>
  `;
}

function renderField(
  field: SetupField,
  copied: string | null,
  onCopy: (field: SetupField) => void,
) {
  return html`
    <div class="api-keys__field">
      <div class="api-keys__field-head">
        <span class="api-keys__field-label">${field.label}</span>
        <button
          type="button"
          class="btn-ghost btn-sm"
          @click=${() => onCopy(field)}
        >
          ${copied === field.label ? "Copied" : "Copy"}
        </button>
      </div>
      <pre class="api-keys__command">${field.value}</pre>
    </div>
  `;
}

function renderSetup(setup: AgentSetup, copied: string | null, onCopy: (field: SetupField) => void) {
  return html`
    <p>${setup.where}:</p>
    ${setup.fields.map((field) => renderField(field, copied, onCopy))}
    ${setup.steps.length ? html`<ol>${setup.steps.map((step) => html`<li>${step}</li>`)}</ol>` : null}
  `;
}

// Inside the new key's detail, as the demo's: the agent picked, then that agent's setup.
function renderConnectAgent(
  setups: AgentSetup[],
  selected: number,
  onSelect: (index: number) => void,
  copied: string | null,
  onCopy: (field: SetupField) => void,
) {
  return html`
    <h3 class="api-keys__subtitle">connect your agent</h3>
    ${renderSegmented(
      "Agent",
      setups.map((setup, index) => ({ value: index, label: setup.agent })),
      selected,
      onSelect,
    )}
    ${renderSetup(setups[selected], copied, onCopy)}
  `;
}

function ApiKeys() {
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [created, setCreated] = useState<CreatedKey | null>(null);
  const [label, setLabel] = useState("");
  const [scope, setScope] = useState<ApiKeyScope>(AGENT_SCOPE);
  const [creating, setCreating] = useState(false);
  const [revokingId, setRevokingId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [agentIndex, setAgentIndex] = useState(0);
  const [copied, setCopied] = useState<string | null>(null);

  const handleCopy = (field: SetupField) => {
    navigator.clipboard.writeText(field.value);
    setCopied(field.label);
    setTimeout(() => setCopied(null), COPIED_FOR_MS);
  };

  const handleSelectAgent = (index: number) => {
    setAgentIndex(index);
    setCopied(null);
  };

  const load = async () => {
    try {
      const { data } = await fetchApiKeys();
      setKeys(data);
    } catch (e) {
      setError(String(e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleLabel = (e: Event) =>
    setLabel((e.target as HTMLInputElement).value);

  const handleCreate = async (e: Event) => {
    e.preventDefault();
    setCreating(true);
    setError(null);
    try {
      const body = await createApiKey({ label, scope });
      // Shown once and never again — it is stored hashed, so there is nothing to show later.
      setCreated({ api_key: body.api_key, scope });
      setLabel("");
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setCreating(false);
    }
  };

  const handleRevoke = async (id: number) => {
    setRevokingId(id);
    try {
      await revokeApiKey(id);
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setRevokingId(null);
    }
  };

  // Only an agent key goes into an app; a full key is for scripts, not agents.
  const agentKey = created?.scope === AGENT_SCOPE ? created.api_key : null;
  // ChatGPT is first (api-key-commands' own test pins it): its own section, the rest by the new key.
  const [chatGpt, ...agents] = agentSetups(window.location.origin, agentKey);
  const createdRow = created
    ? keys.find((key) => !key.revoked_at && key.suffix === created.api_key.slice(-KEY_SUFFIX_LENGTH)) ?? null
    : null;
  // The key just made comes first, so its detail opens at the top of the list.
  const activeKeys = keys
    .filter((key) => !key.revoked_at)
    .sort((a, b) => Number(b === createdRow) - Number(a === createdRow));
  const revokedKeys = keys.filter((key) => key.revoked_at);
  const createdDetail = created
    ? renderInlineDetail(
        "New key",
        "done",
        () => setCreated(null),
        html`
          <div class="api-keys__created">
            <p><b>Copy this now:</b> it is stored hashed and cannot be shown again.</p>
            ${renderField({ label: "Key", value: created.api_key }, copied, handleCopy)}
            <p>To use it from an agent, put this line in your shell profile, not in a chat:</p>
            ${renderField({ label: "Shell profile", value: exportLine(created.api_key) }, copied, handleCopy)}
            ${agentKey
              ? renderConnectAgent(agents, agentIndex, handleSelectAgent, copied, handleCopy)
              : null}
          </div>
        `,
      )
    : null;

  return html`
    <h2 class="pane__section">
      API keys <span class="pane__section-right">${activeKeys.length} active</span>
    </h2>
    <p class="api-keys__hint">
      Agent key: MCP and roster comparisons. Full key: everything your account can do.
    </p>
    ${error ? html`<p class="api-keys__error">${error}</p>` : null}
    ${createdRow ? null : createdDetail}
    ${renderActiveKeys(
      activeKeys,
      revokingId,
      handleRevoke,
      createdRow && createdDetail ? { key_id: createdRow.id, detail: createdDetail } : null,
    )}
    ${renderCreateForm(label, scope, creating, handleLabel, setScope, handleCreate)}

    <connected-apps></connected-apps>

    <h2 class="pane__section">ChatGPT</h2>
    ${renderSetup(chatGpt, copied, handleCopy)}

    ${renderRevokedKeys(revokedKeys)}
  `;
}

customElements.define(
  "api-keys",
  component(ApiKeys as unknown as () => unknown, { useShadowDOM: false }),
);
