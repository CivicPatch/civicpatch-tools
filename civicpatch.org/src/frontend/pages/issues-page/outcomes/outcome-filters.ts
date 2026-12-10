// The rail's outcome filters: which outcomes and only what is running now; and the name search.

import { html } from "lit-html";
import { OUTCOME_LABELS, PIPELINE_OUTCOMES, type PipelineOutcome } from "../../../schemas/pipeline-outcome.js";
import { toggleSelection } from "../../../utils/toggle-selection.js";
import { outcomeGlyph, RUNNING_GLYPH } from "./outcome-cell.js";
import { outcomeCount, type OutcomeFilters, type PipelineFlowStep } from "./outcomes-model.js";

export function renderOutcomeFilters(
  filters: OutcomeFilters,
  flow: PipelineFlowStep[],
  onChange: (next: OutcomeFilters) => void,
) {
  const total = (outcome: PipelineOutcome) => flow.reduce((sum, step) => sum + outcomeCount(step, outcome), 0);
  const running = flow.reduce((sum, step) => sum + step.running, 0);
  return html`<div class="rail-filters outcome-filters">
    <div class="rail-filters__group">
      <div class="rail-filters__label">outcome</div>
      ${PIPELINE_OUTCOMES.map(
        (outcome) => html`<label class="rail-filters__item rail-filters__item--checkbox">
          <input
            type="checkbox"
            class="rail-filters__input"
            .checked=${filters.outcomes.includes(outcome)}
            @change=${() => onChange({ ...filters, outcomes: toggleSelection(filters.outcomes, outcome) })}
          />
          ${outcomeGlyph(outcome)} ${OUTCOME_LABELS[outcome]}
          <span class="rail-filters__count">${total(outcome)}</span>
        </label>`,
      )}
    </div>
    <div class="rail-filters__group">
      <div class="rail-filters__label">running</div>
      <label class="rail-filters__item rail-filters__item--checkbox">
        <input
          type="checkbox"
          class="rail-filters__input"
          .checked=${filters.running}
          @change=${(e: Event) =>
            onChange({ ...filters, running: (e.target as HTMLInputElement).checked, step: null })}
        />
        <span class="outcome-run" aria-hidden="true">${RUNNING_GLYPH}</span> only running now
        <span class="rail-filters__count">${running}</span>
      </label>
      <p class="outcome-filters__note">Overrides the outcome picks.</p>
    </div>
  </div>`;
}

export function renderNameSearch(filters: OutcomeFilters, onChange: (next: OutcomeFilters) => void) {
  return html`<div class="rail-filters outcome-filters">
    <div class="rail-filters__group">
      <label class="rail-filters__label" for="outcome-name-search">jurisdiction</label>
      <input
        id="outcome-name-search"
        type="search"
        class="outcome-filters__search"
        placeholder="name"
        .value=${filters.name_query}
        @change=${(e: Event) => onChange({ ...filters, name_query: (e.target as HTMLInputElement).value.trim() })}
      />
    </div>
  </div>`;
}
