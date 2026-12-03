import { html } from "lit-html";
import { component, useState, useEffect } from "haunted";
import { keyed } from "lit-html/directives/keyed.js";
import { fetchIssueCounts } from "../../api.js";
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
  REPORTED_ISSUES_PATH,
} from "../../components/section-nav/index.ts";
import { PIPELINE_KINDS } from "../../schemas/pipeline-kinds.ts";
import { issueTypeGroups, pipelineLabel } from "./utils.js";
import "../../components/rail-states/rail-states.ts";

// Issues span every state, so no fallback to the navbar's stored state: empty means all states.
const STATE_QUERY_KEY = "state";
// Run issues only, narrowed through the run each issue hangs off; empty means every pipeline.
const PIPELINE_QUERY_KEY = "pipeline";

// Two pages on one component: which issues it lists comes from its path.
const PAGE_TITLES = { [PIPELINE_RUN_ISSUES]: "Pipeline issues", [CHANGESET_ISSUES]: "Reported issues" };

// With a pipeline picked, only the types it has raised, plus any already ticked so they can be unticked.
function typesShown(types, pipelineKind, counts, tags) {
  if (!pipelineKind) return types;
  return types.filter(({ value }) => counts[value] || tags.includes(value));
}

function IssuesPage() {
  const { permissions } = useAuth();
  const kind = window.location.pathname === REPORTED_ISSUES_PATH ? CHANGESET_ISSUES : PIPELINE_RUN_ISSUES;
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
  const pickPipeline = (pipeline) => {
    setPipelineKind(pipeline);
    setParams({ [PIPELINE_QUERY_KEY]: pipeline || null, [sectionParam(PIPELINE_RUN_ISSUES, PAGE)]: "1" });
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
    setParams({ [sectionParam(kind, PAGE)]: "1" });
  };

  const pipelineFilters = html`
    ${RailFilterGroup("pipeline", [
      RailFilterChoice("issues-pipeline", {
        label: "all pipelines",
        checked: !pipelineKind,
        onChange: () => pickPipeline(""),
      }),
      ...PIPELINE_KINDS.map((pipeline) =>
        RailFilterChoice("issues-pipeline", {
          label: pipelineLabel(pipeline),
          checked: pipelineKind === pipeline,
          onChange: () => pickPipeline(pipeline),
        }),
      ),
    ])}
    ${issueTypeGroups(pipelineKind).map(({ label, types }) => {
      const shown = typesShown(types, pipelineKind, counts, tags);
      if (!shown.length) return "";
      return RailFilterGroup(
        label,
        shown.map(({ value, label: typeLabel }) =>
          RailFilterCheck("issues-type", {
            label: typeLabel,
            count: counts[value],
            checked: tags.includes(value),
            onChange: () => toggleTag(value),
          }),
        ),
      );
    })}
  `;
  const isPipeline = kind === PIPELINE_RUN_ISSUES;

  return html`
    <main class="issues-page page-content" data-layout="mux">
      ${PageLinks("admin", adminSection(permissions), window.location.pathname)}
      <div class="sectioned">
      <div class="sectioned__rail">
        <div class="rail-filters">
          ${RailFilterGroup("view", [
            RailFilterChoice("issues-view", { label: "active", checked: !archived, onChange: () => showArchived(false) }),
            RailFilterChoice("issues-view", { label: "archived", checked: archived, onChange: () => showArchived(true) }),
          ])}
          ${isPipeline ? pipelineFilters : ""}
          <civ-rail-states .selected=${stateCode} @state-change=${handleStateChange}></civ-rail-states>
        </div>
      </div>
      <div class="secbody">
      <div class="page-head">
        <h1 class="page-head__title">${PAGE_TITLES[kind]}</h1>
      </div>

      <!-- Keyed: a new filter starts the list afresh, on page 1 with nothing selected. -->
      ${keyed(`${archived}|${pipelineKind}|${tags.join(",")}`, html`<issues-section
        .kind=${kind}
        .stateCode=${stateCode}
        .pipelineKind=${isPipeline ? pipelineKind || null : null}
        .archived=${archived}
        .tags=${isPipeline ? tags : []}
      ></issues-section>`)}
      </div>
      </div>
    </main>
  `;
}

customElements.define("issues-page", component(IssuesPage, { useShadowDOM: false }));
export default IssuesPage;
