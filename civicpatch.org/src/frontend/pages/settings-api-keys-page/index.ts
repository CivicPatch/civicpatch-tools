import { html } from "lit-html";
import { component } from "haunted";
import "../settings-page/api-keys.js";
import { canManageApiKeys } from "../settings-page/api-key-access.js";
import { SectionNav, settingsSection } from "../../components/section-nav/index.js";
import "../../components/panel/panel.css";
import "../settings-page/settings-page.css";

type User = {
  authenticated: boolean;
  username: string | null;
  permissions?: { can_write_config?: boolean };
};

function SettingsApiKeysPage({ user }: { user: string }) {
  let userData: User = { authenticated: false, username: null };
  try {
    userData = user ? JSON.parse(user) : userData;
  } catch (_e) {
    /* fall through with default */
  }
  const canHoldKeys = canManageApiKeys(userData);

  return html`
    <main class="settings-page page-content" data-layout="mux">
      <div class="sectioned">
        ${SectionNav("settings", settingsSection(userData.permissions ?? {}), "/settings/api-keys")}
        <div class="secbody">
          <div class="page-head">
            <h1 class="page-head__title">API keys</h1>
            <span class="page-head__desc">a key carries your own access</span>
          </div>
          ${canHoldKeys ? html`<api-keys></api-keys>` : null}
        </div>
      </div>
    </main>
  `;
}

customElements.define(
  "settings-api-keys-page",
  component(SettingsApiKeysPage as never, {
    useShadowDOM: false,
    observedAttributes: ["user"],
  }),
);
