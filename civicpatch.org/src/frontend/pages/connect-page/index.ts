import { html } from "lit-html";
import { component } from "haunted";
import "./api-keys.js";
import { canManageApiKeys } from "./api-key-access.js";
import "../../components/panel/panel.css";
import "./connect-page.css";

type User = {
  authenticated: boolean;
  username: string | null;
  permissions?: { can_write_config?: boolean };
};

function ConnectPage({ user }: { user: string }) {
  let userData: User = { authenticated: false, username: null };
  try {
    userData = user ? JSON.parse(user) : userData;
  } catch (_e) {
    /* fall through with default */
  }
  const canHoldKeys = canManageApiKeys(userData);

  return html`
    <main class="connect-page page-content" data-layout="mux">
      <div class="sectioned">
        <div class="secbody">
          <div class="page-head">
            <h1 class="page-head__title">Connect</h1>
            <span class="page-head__desc">API keys and MCP setup for your agent</span>
          </div>
          ${canHoldKeys ? html`<api-keys></api-keys>` : null}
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
