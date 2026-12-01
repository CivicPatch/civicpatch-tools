import "./roles-page.css";
import { html } from "lit-html";
import { component, useState } from "haunted";
import "../issues-page/config-editor.js";
import "../../components/unmatched-text/unmatched-text.ts";
import "../../components/panel/panel.css";
import { pane } from "../../components/panel/pane.ts";
import { useAuth } from "../../hooks/useAuth.js";
import {
  SectionNav,
  SectionNavGroup,
  CURRENT_ITEM,
  RailFilterGroup,
  manageSection,
} from "../../components/section-nav/index.ts";
import { useSummary } from "../../hooks/useSummary.js";

const ROLES_ANCHOR = "roles";
const UNMATCHED_ANCHOR = "unmatched";

function RolesPage() {
  const { permissions } = useAuth();
  const [filter, setFilter] = useState("");
  // Global, not scoped to any page's own state — the sidebar badge is a constant
  // "how much is waiting overall" figure, the same wherever it appears.
  const globalSummary = useSummary(true, "");
  return html`
    <main class="roles-page page-content" data-layout="mux">
      <div class="sectioned">
        <div class="sectioned__rail">
          ${SectionNav(
            "manage",
            manageSection(permissions, globalSummary?.open_prs),
            "/roles",
          )}
          <div class="rail-filters">
            ${RailFilterGroup(
              "filter",
              html`<input
                type="search"
                class="roles-page__filter"
                placeholder="Filter roles"
                aria-label="Filter roles"
                .value=${filter}
                @input=${(e) => setFilter(e.target.value)}
              />`,
            )}
          </div>
          <nav class="secnav" aria-label="jump">
            ${SectionNavGroup(
              "jump",
              [
                { label: "Roles", href: `#${ROLES_ANCHOR}` },
                { label: "Unmatched", href: `#${UNMATCHED_ANCHOR}` },
              ],
              "",
              CURRENT_ITEM,
            )}
          </nav>
        </div>
        <div class="secbody">
          ${pane(
            html`<b>roles</b>`,
            null,
            html`<div class="roles-page__body">
              <issues-config-editor
                .filter=${filter}
                .anchor=${ROLES_ANCHOR}
              ></issues-config-editor>
              <h2 class="pane__section" id=${UNMATCHED_ANCHOR}>Unmatched</h2>
              <unmatched-text></unmatched-text>
            </div>`,
          )}
        </div>
      </div>
    </main>
  `;
}

customElements.define("roles-page", component(RolesPage, { useShadowDOM: false }));
