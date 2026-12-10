// Each pipeline's cadence and budget per state, and the trigger to run a state's pass now. Admin
// only: how often a pipeline runs is what it costs.

import { component, useEffect, useState } from "haunted";
import { html, nothing, type TemplateResult } from "lit-html";
import "./pipelines-page.css";
import {
  fetchGlobalPipelineSettings,
  fetchJurisdictionStates,
  fetchPipelineFlow,
  fetchPipelinePanel,
  startStatePass,
} from "../../api.js";
import "../../components/confirm-modal/confirm-modal.ts";
import { pipelineSettingsTitle } from "./pipeline-settings-form.js";
import "./global-budget-form.ts";
import "../../components/rail-states/rail-states.ts";
import type { PipelineFlowStep } from "../issues-page/outcomes/outcomes-model.js";
import { PIPELINE_KINDS, PIPELINE_LABELS, PipelineKind } from "../../schemas/pipeline-kinds.js";
import {
  formatDuration,
  formatUsd,
  type GlobalPanel,
  type PipelinePanel,
} from "./pipeline-settings.js";
import { useAuth } from "../../hooks/useAuth.js";
import {
  PIPELINE_ISSUES_PATH,
  PageLinks,
  RailFilterChoice,
  RailFilterGroup,
  adminSection,
} from "../../components/section-nav/index.js";
import { pipelineLabel } from "../issues-page/utils.js";
import { pane } from "../../components/panel/pane.js";
import { INLINE_DETAIL_SCROLLER, renderInlineDetail } from "../../components/inline-detail/inline-detail.js";
import { renderHead, renderRow } from "./state-list.js";

// The states table is per pipeline; with none picked, the scrape's.
function getPipelineFromUrl(): PipelineKind {
  const value = new URLSearchParams(window.location.search).get("pipeline");
  return PIPELINE_KINDS.find((kind) => kind === value) ?? PipelineKind.PEOPLE;
}

function setPipelineInUrl(kind: PipelineKind): void {
  const params = new URLSearchParams(window.location.search);
  params.set("pipeline", kind);
  window.history.pushState({}, "", `${window.location.pathname}?${params}`);
}

// What is running lives with the pipelines' issues, listed by jurisdiction.
const RUNNING_PATH = `${PIPELINE_ISSUES_PATH}?running=true&list=jurisdictions`;

function getStateFromUrl(): string {
  const val = new URLSearchParams(window.location.search).get("state");
  return val ? val.toLowerCase() : "";
}

function setStateInUrl(code: string): void {
  const params = new URLSearchParams(window.location.search);
  if (code) params.set("state", code);
  else params.delete("state");
  window.history.pushState({}, "", `${window.location.pathname}?${params}`);
}

// One panel per state, in parallel — admin-only and infrequent, so N small requests cost less
// than the batched query and its own cache invalidation would.
async function fetchAllPanels(kind: PipelineKind): Promise<PipelinePanel[]> {
  const states: { code: string }[] = await fetchJurisdictionStates();
  const panels = await Promise.all(states.map((s) => fetchPipelinePanel(s.code, kind)));
  return panels.sort((a: PipelinePanel, b: PipelinePanel) => a.state.localeCompare(b.state));
}

function renderFigure(value: string, label: TemplateResult | string) {
  return html`
    <span class="pipelines-page__ledger-figure">
      <span class="pipelines-page__ledger-n">${value}</span>
      <span class="pipelines-page__ledger-label">${label}</span>
    </span>
  `;
}

function renderLedger(
  panel: GlobalPanel,
  flow: PipelineFlowStep[],
  canEdit: boolean,
  editing: boolean,
  onEdit: () => void,
) {
  const cap = panel.monthly_cap_usd === null ? "no cap" : `of ${formatUsd(panel.monthly_cap_usd)}`;
  const cost = panel.cost_per_run_this_month_usd;
  const seconds = panel.seconds_per_run_this_month;
  const running = flow.reduce((sum, step) => sum + step.running, 0);
  return html`
    <div class="pipelines-page__ledger">
      ${renderFigure(
        formatUsd(panel.spent_this_month_usd),
        html`this month, ${cap}
        ${canEdit
          ? html`<button class="pipelines-page__edit" aria-expanded=${editing ? "true" : "false"} @click=${onEdit}>edit</button>`
          : nothing}`,
      )}
      ${cost !== null ? renderFigure(formatUsd(cost), "avg per run") : nothing}
      ${seconds !== null ? renderFigure(formatDuration(seconds), "avg run time") : nothing}
      ${flow.length ? renderFigure(String(running), html`<a href=${RUNNING_PATH}>running now</a>`) : nothing}
    </div>
  `;
}

function PipelinesPage() {
  const { permissions } = useAuth();
  const [panels, setPanels] = useState<PipelinePanel[] | null>(null);
  const [budget, setBudget] = useState<GlobalPanel | null>(null);
  const [editingBudget, setEditingBudget] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editingState, setEditingState] = useState<string | null>(null);
  const [confirmingState, setConfirmingState] = useState<string | null>(null);
  const [starting, setStarting] = useState<string | null>(null);
  const [scrapeErrors, setScrapeErrors] = useState<Record<string, string>>({});

  // Every state unless one is picked in the rail; the pick narrows the running count and the table.
  const [runsStateCode, setRunsStateCode] = useState(getStateFromUrl());
  const [pipeline, setPipeline] = useState<PipelineKind>(getPipelineFromUrl());
  const [flow, setFlow] = useState<PipelineFlowStep[]>([]);
  const pickState = (code: string) => {
    setStateInUrl(code);
    setRunsStateCode(code);
  };
  const pickPipeline = (kind: PipelineKind) => {
    setPipelineInUrl(kind);
    setPipeline(kind);
  };

  useEffect(() => {
    fetchPipelineFlow(runsStateCode || undefined)
      .then((result: { data: PipelineFlowStep[] }) => setFlow(result.data ?? []))
      .catch(() => setFlow([]));
  }, [runsStateCode]);

  const load = () => {
    setPanels(null);
    fetchAllPanels(pipeline)
      .then(setPanels)
      .catch((err: Error) => setError(err.message));
  };

  const loadBudget = () => {
    fetchGlobalPipelineSettings()
      .then(setBudget)
      .catch(() => setBudget(null));
  };

  useEffect(load, [pipeline]);
  useEffect(loadBudget, []);

  useEffect(() => {
    const onPopState = () => {
      setRunsStateCode(getStateFromUrl());
      setPipeline(getPipelineFromUrl());
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  const toggleEditingState = (state: string) => setEditingState(editingState === state ? null : state);

  const renderSettings = (panel: PipelinePanel) =>
    renderInlineDetail(
      pipelineSettingsTitle(panel),
      "close",
      () => setEditingState(null),
      html`<civ-pipeline-settings-form
        .panel=${panel}
        @settings-saved=${() => {
          setEditingState(null);
          load();
        }}
      ></civ-pipeline-settings-form>`,
    );

  // Confirmed, not fired on click: a batch spends real money and cannot be recalled.
  const confirmScrape = () => {
    const state = confirmingState as string;
    setConfirmingState(null);
    setStarting(state);
    setScrapeErrors((prev) => ({ ...prev, [state]: "" }));
    startStatePass(pipeline, state)
      .catch((err: Error) => setScrapeErrors((prev) => ({ ...prev, [state]: err.message })))
      .finally(() => setStarting(null));
  };

  if (error) return html`<div class="pipelines-page page-content"><p class="pipelines-page__empty">${error}</p></div>`;

  return html`
    <div class="pipelines-page page-content" data-layout="mux">
      ${PageLinks("admin", adminSection(permissions), "/pipelines")}
      <div class="sectioned">
      <div class="sectioned__rail">
        <div class="rail-filters">
          ${RailFilterGroup(
            "pipeline",
            PIPELINE_KINDS.map((kind) =>
              RailFilterChoice("pipelines-pipeline", {
                label: pipelineLabel(kind),
                checked: pipeline === kind,
                onChange: () => pickPipeline(kind),
              }),
            ),
          )}
          <civ-rail-states
            .selected=${runsStateCode}
            @state-change=${(e: CustomEvent) => pickState(e.detail.state)}
          ></civ-rail-states>
        </div>
      </div>
      <div class="secbody">
        <div class="page-head">
          <h1 class="page-head__title">Pipelines</h1>
          ${budget
            ? html`<div class="page-head__end">
                ${renderLedger(budget, flow, !!permissions.can_write_global_config, editingBudget, () =>
                  setEditingBudget(!editingBudget),
                )}
              </div>`
            : nothing}
        </div>

      ${editingBudget && budget
        ? renderInlineDetail(
            "Scrape budget",
            "close",
            () => setEditingBudget(false),
            html`<civ-global-budget-form
              .panel=${budget}
              @settings-saved=${() => {
                setEditingBudget(false);
                loadBudget();
              }}
            ></civ-global-budget-form>`,
          )
        : nothing}

      ${pane(
        html`<b>states</b><span class="pane__title-right">${PIPELINE_LABELS[pipeline].toLowerCase()}</span>`,
        null,
        panels
          ? html`<div class="pipelines-page__list ${INLINE_DETAIL_SCROLLER}">
              ${renderHead(budget)}
              ${panels.filter((panel) => !runsStateCode || panel.state === runsStateCode).map((panel) => {
                const editing = editingState === panel.state;
                return html`
                  ${renderRow(panel, budget, editing, toggleEditingState, setConfirmingState, starting, scrapeErrors[panel.state] || null)}
                  ${editing ? renderSettings(panel) : nothing}
                `;
              })}
            </div>`
          : html`<p class="pipelines-page__empty">Loading…</p>`,
      )}

      ${confirmingState
        ? html`<civ-confirm-modal
            .heading=${`Run ${PIPELINE_LABELS[pipeline].toLowerCase()} for ${confirmingState.toUpperCase()}?`}
            .message=${`Runs every jurisdiction in ${confirmingState.toUpperCase()} that is due, however many that is. They cost money to run and cannot be stopped once started.`}
            .confirmLabel=${"Start"}
            .variant=${"danger"}
            @confirm=${confirmScrape}
            @cancel=${() => setConfirmingState(null)}
          ></civ-confirm-modal>`
        : nothing}
      </div>
      </div>
    </div>
  `;
}

customElements.define("pipelines-page", component(PipelinesPage as any, { useShadowDOM: false }));
