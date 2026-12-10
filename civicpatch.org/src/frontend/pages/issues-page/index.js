import { html } from "lit-html";
import { component, useState } from "haunted";
import { keyed } from "lit-html/directives/keyed.js";
import { CHANGESET_ISSUES } from "./issue-sections.ts";
import { PAGE, readParam, sectionParam, setParams } from "./issues-section.ts";
import "./config-editor.js";
import "./issues-page.css";
import "./pipeline-issues-page.ts";
import { useAuth } from "../../hooks/useAuth.js";
import {
  PageLinks,
  adminSection,
  RailFilterGroup,
  RailFilterChoice,
  REPORTED_ISSUES_PATH,
} from "../../components/section-nav/index.ts";
import "../../components/rail-states/rail-states.ts";

// Issues span every state, so no fallback to the navbar's stored state: empty means all states.
const STATE_QUERY_KEY = "state";

// What reviewers reported. The pipelines' own issues are pipeline-issues-page's.
function ReportedIssuesPage() {
  const { permissions } = useAuth();
  const [stateCode, setStateCode] = useState(readParam(STATE_QUERY_KEY).toLowerCase());
  const handleStateChange = (e) => {
    const code = (e.detail.state || "").toLowerCase();
    setStateCode(code);
    setParams({ [STATE_QUERY_KEY]: code || null });
  };
  const [archived, setArchived] = useState(false);
  const showArchived = (next) => {
    setArchived(next);
    setParams({ [sectionParam(CHANGESET_ISSUES, PAGE)]: "1" });
  };

  return html`
    <div class="issues-page page-content" data-layout="mux">
      ${PageLinks("admin", adminSection(permissions), window.location.pathname)}
      <div class="sectioned">
      <div class="sectioned__rail">
        <div class="rail-filters">
          ${RailFilterGroup("view", [
            RailFilterChoice("issues-view", { label: "active", checked: !archived, onChange: () => showArchived(false) }),
            RailFilterChoice("issues-view", { label: "archived", checked: archived, onChange: () => showArchived(true) }),
          ])}
          <civ-rail-states .selected=${stateCode} @state-change=${handleStateChange}></civ-rail-states>
        </div>
      </div>
      <div class="secbody">
      <div class="page-head">
        <h1 class="page-head__title">Reported issues</h1>
      </div>

      <!-- Keyed: a new filter starts the list afresh, on page 1 with nothing selected. -->
      ${keyed(`${archived}`, html`<issues-section
        .kind=${CHANGESET_ISSUES}
        .stateCode=${stateCode}
        .pipelineKind=${null}
        .archived=${archived}
        .tags=${[]}
        .cellQuery=${new URLSearchParams()}
      ></issues-section>`)}
      </div>
      </div>
    </div>
  `;
}

customElements.define("reported-issues-page", component(ReportedIssuesPage, { useShadowDOM: false }));

// Two pages on one element: which issues it lists comes from its path.
function IssuesPage() {
  return window.location.pathname === REPORTED_ISSUES_PATH
    ? html`<reported-issues-page></reported-issues-page>`
    : html`<pipeline-issues-page></pipeline-issues-page>`;
}

customElements.define("issues-page", component(IssuesPage, { useShadowDOM: false }));
export default IssuesPage;
