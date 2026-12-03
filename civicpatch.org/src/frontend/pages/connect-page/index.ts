import { html, nothing } from "lit-html";
import { component, useState } from "haunted";
import { canManageApiKeys } from "./api-key-access.js";
import { agentSetups, type AgentSetup, type SetupField } from "./api-key-commands.js";
import { AGENT_SCOPE } from "./api-key-tables.js";
import { renderKeysView } from "./api-keys.js";
import { renderConnectedApps, useConnectedApps } from "./connected-apps.js";
import { renderAgentSetup, renderKeyForm, renderNewKey, type Copier } from "./setup-view.js";
import { useApiKeys } from "./use-api-keys.js";
import { RailFilterChoice, RailFilterGroup } from "../../components/section-nav/index.js";
import "../../components/action-btn/action-btn.css";
import "../../components/panel/panel.css";
import "./connect-page.css";

type User = {
  authenticated: boolean;
  username: string | null;
  permissions?: { can_write_config?: boolean };
};

// The view is in the URL, so a setup can be linked to.
const VIEW_QUERY_KEY = "view";
const KEYS_VIEW = "keys";
const APPS_VIEW = "apps";
const RAIL_NAME = "connect-view";
const DOCS_PATH = "/docs";
const COPIED_FOR_MS = 1500;

const slugOf = (setup: AgentSetup) => setup.agent.toLowerCase().replace(/[^a-z0-9]+/g, "-");

function readView(): string {
  return new URLSearchParams(window.location.search).get(VIEW_QUERY_KEY) ?? "";
}

function writeView(view: string) {
  const params = new URLSearchParams(window.location.search);
  params.set(VIEW_QUERY_KEY, view);
  window.history.replaceState({}, "", `${window.location.pathname}?${params}`);
}

function useCopier(): Copier {
  const [copied, setCopied] = useState<string | null>(null);
  const onCopy = (field: SetupField) => {
    navigator.clipboard.writeText(field.value);
    setCopied(field.label);
    setTimeout(() => setCopied(null), COPIED_FOR_MS);
  };
  return { copied, onCopy };
}

function ConnectPage({ user }: { user: string }) {
  let userData: User = { authenticated: false, username: null };
  try {
    userData = user ? JSON.parse(user) : userData;
  } catch (_e) {
    /* fall through with default */
  }
  const canHoldKeys = canManageApiKeys(userData);
  const keys = useApiKeys(canHoldKeys);
  const apps = useConnectedApps(canHoldKeys);
  const copier = useCopier();
  const [view, setView] = useState(readView);
  const [revokedShown, setRevokedShown] = useState(false);

  const pick = (next: string) => {
    setView(next);
    writeView(next);
  };

  // Only an agent key goes into an agent; a full key is for scripts.
  const agentKey = keys.created?.scope === AGENT_SCOPE ? keys.created.api_key : null;
  const setups = agentSetups(window.location.origin, agentKey);
  const shown = setups.find((setup) => slugOf(setup) === view) ?? (view === KEYS_VIEW || view === APPS_VIEW ? null : setups[0]);
  const current = shown ? slugOf(shown) : view;

  const keyStep = agentKey
    ? html`<p>Your agent key.</p>${renderNewKey(agentKey, copier)}`
    : html`<p>Make an agent key.</p>${renderKeyForm(keys)}`;

  const body = shown
    ? renderAgentSetup(shown, keyStep, copier)
    : current === KEYS_VIEW
      ? renderKeysView(keys, copier, { shown: revokedShown, onToggle: () => setRevokedShown(!revokedShown) })
      : renderConnectedApps(apps);

  const choice = (value: string, label: string, count?: number) =>
    RailFilterChoice(RAIL_NAME, { label, count, checked: current === value, onChange: () => pick(value) });

  const rail = html`<div class="sectioned__rail">
    <div class="rail-filters">
      ${RailFilterGroup("MCP", [
        ...setups.map((setup) => choice(slugOf(setup), setup.agent)),
        choice(APPS_VIEW, "connected apps", apps.apps.length),
      ])}
      ${RailFilterGroup("API", [
        choice(KEYS_VIEW, "API keys", keys.keys.filter((key) => !key.revoked_at).length),
        html`<a class="rail-filters__item connect-docs" href=${DOCS_PATH}>documentation</a>`,
      ])}
    </div>
  </div>`;

  return html`
    <main class="connect-page page-content" data-layout="mux">
      <div class="sectioned">
        ${canHoldKeys ? rail : nothing}
        <div class="secbody">
          <div class="page-head">
            <h1 class="page-head__title">Connect</h1>
            <span class="page-head__desc">MCP and API access</span>
          </div>
          ${canHoldKeys ? body : nothing}
        </div>
      </div>
    </main>
  `;
}

customElements.define(
  "connect-page",
  component(ConnectPage as never, {
    useShadowDOM: false,
    observedAttributes: ["user"],
  }),
);
