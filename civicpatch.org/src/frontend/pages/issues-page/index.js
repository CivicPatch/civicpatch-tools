import "../../components/action-btn/action-btn.css";
import { html } from "lit-html";
import { component, useState, useEffect } from "haunted";
import { keyed } from "lit-html/directives/keyed.js";
import { fetchIssueCounts } from "../../api.js";
import { useLocalStorage, PERSIST_FOREVER } from "../../hooks/use-local-storage.js";
import { STORAGE_KEYS } from "../../utils/storage-keys.js";
import { PIPELINE_RUN_ISSUES, CHANGESET_ISSUES } from "./issue-sections.ts";
import { PAGE, TAGS, sectionParam, readParam, setParams } from "./issues-section.ts";
import "./config-editor.js";
import "./issues-page.css";
import { useAuth } from "../../hooks/useAuth.js";
import {
  SectionNav,
  adminSection,
  RailFilterGroup,
  RailFilterButton,
} from "../../components/section-nav/index.ts";
import { KNOWN_ISSUE_TYPES } from "../../schemas/issue-types.js";
import "../../components/select-state/select-state.js";

// Issues span every state, so no fallback to the navbar's stored state: empty means all states.
const STATE_QUERY_KEY = "state";

function IssuesPage() {
  const { permissions } = useAuth();
  const [stateCode, setStateCode] = useState(readParam(STATE_QUERY_KEY).toLowerCase());
  const handleStateChange = (e) => {
    const code = (e.detail.state || "").toLowerCase();
    setStateCode(code);
    setParams({ [STATE_QUERY_KEY]: code || null });
  };

  const [tags, setTags] = useState(() =>
    readParam(sectionParam(PIPELINE_RUN_ISSUES, TAGS)).split(",").filter(Boolean),
  );
  const [counts, setCounts] = useState({});
  useEffect(() => {
    fetchIssueCounts(stateCode, PIPELINE_RUN_ISSUES).then((r) => setCounts(r.data || {})).catch(() => {});
  }, [stateCode]);
  const toggleTag = (value) => {
    const next = tags.includes(value) ? tags.filter((t) => t !== value) : [...tags, value];
    setTags(next);
    setParams({
      [sectionParam(PIPELINE_RUN_ISSUES, PAGE)]: "1",
      [sectionParam(PIPELINE_RUN_ISSUES, TAGS)]: next.length ? next.join(",") : null,
    });
  };
  const [archived, setArchived] = useState(false);
  const showArchived = (next) => {
    setArchived(next);
    setParams({
      [sectionParam(PIPELINE_RUN_ISSUES, PAGE)]: "1",
      [sectionParam(CHANGESET_ISSUES, PAGE)]: "1",
    });
  };

  // One key, held here: two sections writing one localStorage entry would clobber each other.
  const [openSections, setOpenSections] = useLocalStorage(
    STORAGE_KEYS.ISSUES_OPEN_SECTIONS,
    { [PIPELINE_RUN_ISSUES]: true, [CHANGESET_ISSUES]: true },
    { ttl: PERSIST_FOREVER },
  );
  const toggle = (kind) => setOpenSections({ ...openSections, [kind]: !openSections[kind] });

  return html`
    <main class="issues-page page-content" data-layout="mux">
      <div class="page-head">
        <h1 class="page-head__title">Issues</h1>
      </div>

      <div class="sectioned">
      <div class="sectioned__rail">
        ${SectionNav("admin", adminSection(permissions), "/issues")}
        <div class="rail-filters">
          ${RailFilterGroup("view", [
            RailFilterButton({ label: "active", pressed: !archived, onToggle: () => showArchived(false) }),
            RailFilterButton({ label: "archived", pressed: archived, onToggle: () => showArchived(true) }),
          ])}
          ${RailFilterGroup(
            "type",
            KNOWN_ISSUE_TYPES.map(({ value, label }) =>
              RailFilterButton({
                label,
                count: counts[value],
                pressed: tags.includes(value),
                onToggle: () => toggleTag(value),
              }),
            ),
          )}
          ${RailFilterGroup(
            "state",
            html`<civ-select-state .selected=${stateCode} @state-change=${handleStateChange}></civ-select-state>`,
          )}
        </div>
      </div>
      <div class="secbody">

      <!-- Keyed: a new filter starts each section afresh, on page 1 with nothing selected. -->
      ${keyed(`${archived}|${tags.join(",")}`, html`<issues-section
        .kind=${PIPELINE_RUN_ISSUES}
        .stateCode=${stateCode}
        .open=${openSections[PIPELINE_RUN_ISSUES] !== false}
        .archived=${archived}
        .tags=${tags}
        @section-toggle=${() => toggle(PIPELINE_RUN_ISSUES)}
      ></issues-section>`)}

      ${keyed(String(archived), html`<issues-section
        .kind=${CHANGESET_ISSUES}
        .stateCode=${stateCode}
        .open=${openSections[CHANGESET_ISSUES] !== false}
        .archived=${archived}
        .tags=${[]}
        @section-toggle=${() => toggle(CHANGESET_ISSUES)}
      ></issues-section>`)}
      </div>
      </div>
    </main>
  `;
}

customElements.define("issues-page", component(IssuesPage, { useShadowDOM: false }));
export default IssuesPage;
