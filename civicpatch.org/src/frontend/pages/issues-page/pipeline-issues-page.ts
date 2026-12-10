// The pipelines' issues: how each pipeline stands, then the issues or the jurisdictions they sit on.
// The rail's picks narrow all three.

import { html } from "lit-html";
import { component, useEffect, useState } from "haunted";
import { keyed } from "lit-html/directives/keyed.js";
import { fetchIssueCounts } from "../../api.js";
import { useAuth } from "../../hooks/useAuth.js";
import {
  PageLinks,
  RailFilterCheck,
  RailFilterChoice,
  RailFilterGroup,
  adminSection,
} from "../../components/section-nav/index.js";
import "../../components/rail-states/rail-states.js";
import { PIPELINE_KINDS, type PipelineKind } from "../../schemas/pipeline-kinds.js";
import type { PipelineOutcome } from "../../schemas/pipeline-outcome.js";
import { PIPELINE_RUN_ISSUES } from "./issue-sections.js";
import { PAGE, TAGS, readParam, sectionParam, setParams } from "./issues-section.js";
import { issueTypeGroups, pipelineLabel } from "./utils.js";
import { renderNameSearch, renderOutcomeFilters } from "./outcomes/outcome-filters.js";
import { renderOutcomes } from "./outcomes/outcomes.js";
import { cellQuery, OutcomeList } from "./outcomes/outcomes-model.js";
import { useOutcomes } from "./outcomes/use-outcomes.js";
import "./issues-page.css";

// Issues span every state, so no fallback to the navbar's stored state: empty means all states.
const STATE_QUERY_KEY = "state";
// Narrowed through the run each issue hangs off; empty means every pipeline.
const PIPELINE_QUERY_KEY = "pipeline";

function readPipeline(): PipelineKind | null {
  const value = readParam(PIPELINE_QUERY_KEY);
  return PIPELINE_KINDS.find((kind) => kind === value) ?? null;
}

function PipelineIssuesPage() {
  const { permissions } = useAuth();
  const [stateCode, setStateCode] = useState(readParam(STATE_QUERY_KEY).toLowerCase());
  const [pipelineKind, setPipelineKind] = useState<PipelineKind | null>(readPipeline());
  const [tags, setTags] = useState<string[]>(() =>
    readParam(sectionParam(PIPELINE_RUN_ISSUES, TAGS)).split(",").filter(Boolean),
  );
  const [archived, setArchived] = useState(false);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const outcomes = useOutcomes({ stateCode, pipeline: pipelineKind, issueTypes: tags });
  const { filters, setFilters } = outcomes;
  const cells = cellQuery(filters);
  const cellKey = cells.toString();

  useEffect(() => {
    fetchIssueCounts(stateCode, PIPELINE_RUN_ISSUES, pipelineKind, cells)
      .then((r: { data?: Record<string, number> }) => setCounts(r.data || {}))
      .catch(() => {});
  }, [stateCode, pipelineKind, cellKey]);

  const firstPage = { [sectionParam(PIPELINE_RUN_ISSUES, PAGE)]: "1" };
  const pickState = (code: string) => {
    setStateCode(code.toLowerCase());
    setParams({ [STATE_QUERY_KEY]: code.toLowerCase() || null });
  };
  const pickPipeline = (kind: PipelineKind | null) => {
    setPipelineKind(kind);
    setParams({ [PIPELINE_QUERY_KEY]: kind, ...firstPage });
  };
  const toggleTag = (value: string) => {
    const next = tags.includes(value) ? tags.filter((tag) => tag !== value) : [...tags, value];
    setTags(next);
    setParams({ ...firstPage, [sectionParam(PIPELINE_RUN_ISSUES, TAGS)]: next.length ? next.join(",") : null });
  };
  const showArchived = (next: boolean) => {
    setArchived(next);
    setParams(firstPage);
  };

  const actions = {
    pickOutcome: (kind: PipelineKind, outcome: PipelineOutcome) => {
      pickPipeline(kind);
      setFilters({ ...filters, outcomes: [outcome], running: false, step: null });
    },
    pickStep: (kind: PipelineKind, step: string) => {
      const again = pipelineKind === kind && filters.step === step;
      pickPipeline(kind);
      setFilters({ ...filters, step: again ? null : step, list: OutcomeList.JURISDICTIONS });
    },
    showRunning: () => setFilters({ ...filters, running: true, step: null }),
  };

  const issueList = keyed(
    `${archived}|${pipelineKind}|${tags.join(",")}|${cellKey}`,
    html`<issues-section
      .kind=${PIPELINE_RUN_ISSUES}
      .stateCode=${stateCode}
      .pipelineKind=${pipelineKind}
      .archived=${archived}
      .tags=${tags}
      .cellQuery=${cells}
    ></issues-section>`,
  );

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
          </div>
          ${renderOutcomeFilters(filters, outcomes.flow, setFilters)}
          <div class="rail-filters">
            ${RailFilterGroup("pipeline", [
              RailFilterChoice("issues-pipeline", {
                label: "all pipelines",
                checked: !pipelineKind,
                onChange: () => pickPipeline(null),
              }),
              ...PIPELINE_KINDS.map((kind) =>
                RailFilterChoice("issues-pipeline", {
                  label: pipelineLabel(kind),
                  checked: pipelineKind === kind,
                  onChange: () => pickPipeline(kind),
                }),
              ),
            ])}
            ${issueTypeGroups(pipelineKind).map(({ label, types }: { label: string; types: { value: string; label: string }[] }) =>
              RailFilterGroup(
                label,
                types.map(({ value, label: typeLabel }) =>
                  RailFilterCheck("issues-type", {
                    label: typeLabel,
                    count: counts[value] ?? 0,
                    checked: tags.includes(value),
                    onChange: () => toggleTag(value),
                  }),
                ),
              ),
            )}
          </div>
          ${renderNameSearch(filters, setFilters)}
          <div class="rail-filters">
            <civ-rail-states
              .selected=${stateCode}
              @state-change=${(e: CustomEvent) => pickState(e.detail.state || "")}
            ></civ-rail-states>
          </div>
        </div>
        <div class="secbody">
          <div class="page-head">
            <h1 class="page-head__title">Pipeline issues</h1>
          </div>
          ${renderOutcomes(outcomes, pipelineKind, actions, !!permissions.can_cancel_pipeline_run, issueList)}
        </div>
      </div>
    </div>
  `;
}

customElements.define("pipeline-issues-page", component(PipelineIssuesPage, { useShadowDOM: false }));
