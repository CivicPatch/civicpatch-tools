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
  PageLinks,
  adminSection,
  RailFilterGroup,
  RailFilterChoice,
  RailFilterCheck,
} from "../../components/section-nav/index.ts";
import { KNOWN_ISSUE_TYPES } from "../../schemas/issue-types.js";
import { PIPELINE_KINDS, PIPELINE_LABELS } from "../../schemas/pipeline-kinds.ts";
import "../../components/rail-states/rail-states.ts";

// Issues span every state, so no fallback to the navbar's stored state: empty means all states.
const STATE_QUERY_KEY = "state";
// Run issues only, narrowed through the run each issue hangs off; empty means every pipeline.
const PIPELINE_QUERY_KEY = "pipeline";

// With a pipeline picked, only the types it has raised, plus any already ticked so they can be unticked.
function typesShown(pipelineKind, counts, tags) {
  if (!pipelineKind) return KNOWN_ISSUE_TYPES;
  return KNOWN_ISSUE_TYPES.filter(({ value }) => counts[value] || tags.includes(value));
}

function IssuesPage() {
  const { permissions } = useAuth();
  const [stateCode, setStateCode] = useState(readParam(STATE_QUERY_KEY).toLowerCase());
  const handleStateChange = (e) => {
    const code = (e.detail.state || "").toLowerCase();
    setStateCode(code);
    setParams({ [STATE_QUERY_KEY]: code || null });
  };

  const [pipelineKind, setPipelineKind] = useState(() => {
    const value = readParam(PIPELINE_QUERY_KEY);
    return PIPELINE_KINDS.includes(value) ? value : "";
  });
  const pickPipeline = (kind) => {
    setPipelineKind(kind);
    setParams({ [PIPELINE_QUERY_KEY]: kind || null, [sectionParam(PIPELINE_RUN_ISSUES, PAGE)]: "1" });
  };

  const [tags, setTags] = useState(() =>
    readParam(sectionParam(PIPELINE_RUN_ISSUES, TAGS)).split(",").filter(Boolean),
  );
  const [counts, setCounts] = useState({});
  useEffect(() => {
    fetchIssueCounts(stateCode, PIPELINE_RUN_ISSUES, pipelineKind || null)
      .then((r) => setCounts(r.data || {}))
      .catch(() => {});
  }, [stateCode, pipelineKind]);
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
      ${PageLinks("admin", adminSection(permissions), "/issues")}
      <div class="page-head">
        <h1 class="page-head__title">Issues</h1>
      </div>

      <div class="sectioned">
      <div class="sectioned__rail">
        <div class="rail-filters">
          ${RailFilterGroup("view", [
            RailFilterChoice("issues-view", { label: "active", checked: !archived, onChange: () => showArchived(false) }),
            RailFilterChoice("issues-view", { label: "archived", checked: archived, onChange: () => showArchived(true) }),
          ])}
          ${RailFilterGroup("pipeline", [
            RailFilterChoice("issues-pipeline", {
              label: "all pipelines",
              checked: !pipelineKind,
              onChange: () => pickPipeline(""),
            }),
            ...PIPELINE_KINDS.map((kind, index) =>
              RailFilterChoice("issues-pipeline", {
                label: `${index + 1} ${PIPELINE_LABELS[kind].toLowerCase()}`,
                checked: pipelineKind === kind,
                onChange: () => pickPipeline(kind),
              }),
            ),
          ])}
          ${RailFilterGroup(
            "type",
            typesShown(pipelineKind, counts, tags).map(({ value, label }) =>
              RailFilterCheck("issues-type", {
                label,
                count: counts[value],
                checked: tags.includes(value),
                onChange: () => toggleTag(value),
              }),
            ),
          )}
          <civ-rail-states .selected=${stateCode} @state-change=${handleStateChange}></civ-rail-states>
        </div>
      </div>
      <div class="secbody">

      <!-- Keyed: a new filter starts each section afresh, on page 1 with nothing selected. -->
      ${keyed(`${archived}|${pipelineKind}|${tags.join(",")}`, html`<issues-section
        .kind=${PIPELINE_RUN_ISSUES}
        .stateCode=${stateCode}
        .pipelineKind=${pipelineKind || null}
        .open=${openSections[PIPELINE_RUN_ISSUES] !== false}
        .archived=${archived}
        .tags=${tags}
        @section-toggle=${() => toggle(PIPELINE_RUN_ISSUES)}
      ></issues-section>`)}

      ${keyed(String(archived), html`<issues-section
        .kind=${CHANGESET_ISSUES}
        .stateCode=${stateCode}
        .pipelineKind=${null}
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
