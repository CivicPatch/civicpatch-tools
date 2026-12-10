// The page body's outcome views: the flow, then the issues or the jurisdictions they sit on, with the
// jurisdiction panel beside the jurisdictions.

import "./outcomes.css";
import { html } from "lit-html";
import { ref } from "lit/directives/ref.js";
import type { DirectiveResult } from "lit-html/directive.js";
import { Pagination } from "../../../components/pagination/index.js";
import { pane } from "../../../components/panel/pane.js";
import type { PipelineKind } from "../../../schemas/pipeline-kinds.js";
import { renderOutcomeFlow, type FlowActions } from "./outcome-flow.js";
import { renderOutcomePanel } from "./outcome-panel.js";
import { renderOutcomeTable } from "./outcome-table.js";
import { OutcomeList, type OutcomeFilters } from "./outcomes-model.js";
import type { Outcomes } from "./use-outcomes.js";

const LIST_NAME = "outcome-list";
const LIST_LABELS: Record<OutcomeList, string> = {
  [OutcomeList.ISSUES]: "Issues",
  [OutcomeList.JURISDICTIONS]: "Jurisdictions",
};

function renderListPick(filters: OutcomeFilters, onChange: (next: OutcomeFilters) => void) {
  return html`<div class="page-links" role="radiogroup" aria-label="List">
    ${Object.values(OutcomeList).map(
      (list) => html`<label class="page-links__item outcome-views__item ${filters.list === list ? "page-links__item--on" : ""}">
        <input
          type="radio"
          class="rail-filters__input"
          name=${LIST_NAME}
          .checked=${filters.list === list}
          @change=${() => onChange({ ...filters, list })}
        />${LIST_LABELS[list]}
      </label>`,
    )}
  </div>`;
}

function renderJurisdictions(outcomes: Outcomes, canCancel: boolean) {
  const pager = Pagination({
    page: outcomes.page,
    totalPages: outcomes.totalPages,
    onPrevious: () => outcomes.goTo(outcomes.page - 1),
    onNext: () => outcomes.goTo(outcomes.page + 1),
    perPage: outcomes.perPage,
    onPerPageChange: outcomes.setPerPage,
  });
  const selectedRow = outcomes.rows.find((row) => row.jurisdiction_ocdid === outcomes.selected) ?? null;
  return html`<div class="outcomes">
    <div class="outcomes__main" ${ref(outcomes.listRef)}>
      ${outcomes.rowsLoaded
        ? html`${pager}${renderOutcomeTable(outcomes.rows, outcomes.selected, outcomes.select)}${pager}`
        : html`<p class="outcomes__empty">Loading…</p>`}
    </div>
    <aside class="outcomes__panel" aria-label="Jurisdiction">
      ${pane(
        html`<b>jurisdiction</b>`,
        null,
        renderOutcomePanel(selectedRow, canCancel, outcomes.cancelling, outcomes.cancel),
      )}
    </aside>
  </div>`;
}

export function renderOutcomes(
  outcomes: Outcomes,
  picked: PipelineKind | null,
  actions: FlowActions,
  canCancel: boolean,
  issueList: DirectiveResult,
) {
  const { filters, setFilters } = outcomes;
  return html`
    ${renderOutcomeFlow(outcomes.flow, outcomes.neverRun, filters, picked, actions)}
    ${renderListPick(filters, setFilters)}
    ${filters.list === OutcomeList.JURISDICTIONS ? renderJurisdictions(outcomes, canCancel) : issueList}
  `;
}
