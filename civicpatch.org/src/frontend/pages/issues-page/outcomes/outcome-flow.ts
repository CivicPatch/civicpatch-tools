// The pipelines left to right. Each card shows its outcomes, or, with only running now, its runs in
// flight by step. Picking an outcome or a step narrows the rail to that pipeline.

import "./outcome-flow.css";
import { html, nothing } from "lit-html";
import { PIPELINE_KINDS, PIPELINE_LABELS, type PipelineKind } from "../../../schemas/pipeline-kinds.js";
import { OUTCOME_LABELS, PIPELINE_OUTCOMES, type PipelineOutcome } from "../../../schemas/pipeline-outcome.js";
import { outcomeGlyph, RUNNING_GLYPH, stepName } from "./outcome-cell.js";
import { outcomeCount, type OutcomeFilters, type PipelineFlowStep } from "./outcomes-model.js";

export interface FlowActions {
  pickOutcome: (kind: PipelineKind, outcome: PipelineOutcome) => void;
  pickStep: (kind: PipelineKind, step: string) => void;
  showRunning: () => void;
}

const ARROW = html`<span class="outcome-flow__arrow" aria-hidden="true">→</span>`;

function outcomeBar(step: PipelineFlowStep) {
  const total = PIPELINE_OUTCOMES.reduce((sum, outcome) => sum + outcomeCount(step, outcome), 0) || 1;
  return html`<div class="outcome-flow__bar" aria-hidden="true">
    ${PIPELINE_OUTCOMES.map(
      (outcome) =>
        html`<span class="outcome-flow__bar-part outcome-flow__bar-part--${outcome}"
          style="width:${(outcomeCount(step, outcome) / total) * 100}%"></span>`,
    )}
  </div>`;
}

function outcomeCard(step: PipelineFlowStep, filters: OutcomeFilters, picked: PipelineKind | null, actions: FlowActions) {
  const isPicked = (outcome: PipelineOutcome) =>
    picked === step.kind && filters.outcomes.length === 1 && filters.outcomes[0] === outcome;
  return html`
    ${step.running
      ? html`<button type="button" class="outcome-flow__run-link" @click=${actions.showRunning}>
          ${RUNNING_GLYPH} ${step.running} running now
        </button>`
      : html`<span class="outcome-flow__run-link outcome-flow__run-link--none">nothing running</span>`}
    ${outcomeBar(step)}
    <div class="outcome-flow__legend">
      ${PIPELINE_OUTCOMES.map((outcome) =>
        outcomeCount(step, outcome)
          ? html`<button
              type="button"
              class="outcome-flow__count"
              title=${OUTCOME_LABELS[outcome]}
              aria-label=${`${OUTCOME_LABELS[outcome]}: ${outcomeCount(step, outcome)}`}
              aria-pressed=${isPicked(outcome) ? "true" : "false"}
              @click=${() => actions.pickOutcome(step.kind, outcome)}
            >
              ${outcomeGlyph(outcome)} ${outcomeCount(step, outcome)}
            </button>`
          : nothing,
      )}
    </div>
  `;
}

function runningCard(step: PipelineFlowStep, filters: OutcomeFilters, picked: PipelineKind | null, actions: FlowActions) {
  const isPicked = (name: string) => picked === step.kind && filters.step === name;
  return html`
    <p class="outcome-flow__big">${step.running} <span>running now</span></p>
    <div class="outcome-flow__picks">
      ${step.running_steps.map(
        (count, index) => html`<button
          type="button"
          class="outcome-flow__pick outcome-flow__pick--step"
          aria-pressed=${isPicked(count.step) ? "true" : "false"}
          ?disabled=${count.count === 0}
          @click=${() => actions.pickStep(step.kind, count.step)}
        >
          <span class="outcome-flow__step-num">${index + 1}</span>
          <span class="outcome-flow__pick-name">${stepName(count.step)}</span>
          <span class="outcome-flow__step-bar" aria-hidden="true"
            ><i style="width:${step.running ? (count.count / step.running) * 100 : 0}%"></i
          ></span>
          <span class="outcome-flow__pick-count">${count.count}</span>
        </button>`,
      )}
    </div>
  `;
}

export function renderOutcomeFlow(
  flow: PipelineFlowStep[],
  neverRun: number,
  filters: OutcomeFilters,
  picked: PipelineKind | null,
  actions: FlowActions,
) {
  const card = filters.running ? runningCard : outcomeCard;
  return html`
    ${filters.running ? nothing : html`<p class="outcome-flow__never">${neverRun} jurisdictions never run, left out of the counts</p>`}
    <div class="outcome-flow">
      ${PIPELINE_KINDS.map((kind, index) => {
        const step = flow.find((each) => each.kind === kind);
        return html`${index > 0 ? ARROW : nothing}
          <section class="outcome-flow__card" aria-label=${`Pipeline ${index + 1}, ${PIPELINE_LABELS[kind]}`}>
            <h2 class="outcome-flow__title">${PIPELINE_LABELS[kind]}</h2>
            <span class="outcome-flow__num">pipeline ${index + 1}</span>
            ${step ? card(step, filters, picked, actions) : html`<p class="outcome-flow__none">Loading…</p>`}
          </section>`;
      })}
    </div>
  `;
}
