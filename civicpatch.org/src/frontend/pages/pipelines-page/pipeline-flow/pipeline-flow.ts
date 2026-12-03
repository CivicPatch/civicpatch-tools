// The pipelines in run order, drawn as a flow: law, then the organizations it sets up, then the
// people in them. Each step says how many run and are due; picking one filters the page to it.

import "./pipeline-flow.css";
import { html } from "lit-html";
import { pane } from "../../../components/panel/pane.js";
import { PIPELINE_KINDS, PIPELINE_LABELS, type PipelineKind } from "../../../schemas/pipeline-kinds.js";
import { type PipelineFlowStep } from "./use-pipeline-flow.js";

const FLOW_NAME = "pipeline";

const ARROW = html`<span class="pipeline-flow__edge" aria-hidden="true"
  ><svg width="10" height="20" viewBox="0 0 10 20">
    <path d="M5 0v16M1 12l4 6 4-6" fill="none" stroke="currentColor" stroke-width="1.5" /></svg
></span>`;

function renderStep(
  kind: PipelineKind,
  index: number,
  step: PipelineFlowStep | undefined,
  picked: PipelineKind | null,
  onPick: (kind: PipelineKind) => void,
) {
  return html`<label class="pipeline-flow__step">
    <input
      type="radio"
      class="rail-filters__input"
      name=${FLOW_NAME}
      .checked=${picked === kind}
      @change=${() => onPick(kind)}
    />
    <span class="pipeline-flow__name">
      <span>${PIPELINE_LABELS[kind]}</span><span class="pipeline-flow__num">pipeline ${index + 1}</span>
    </span>
    <span class="pipeline-flow__figs">
      <span><b>${step?.running ?? "–"}</b>running</span>
      <span class=${step?.due ? "pipeline-flow__fig--due" : ""}><b>${step?.due ?? "–"}</b>due</span>
      <span><b>${step?.open_issues ?? "–"}</b>issues</span>
    </span>
  </label>`;
}

export function renderPipelineFlow(
  steps: PipelineFlowStep[],
  picked: PipelineKind | null,
  onPick: (kind: PipelineKind) => void,
) {
  return pane(
    html`<b>filter by pipeline</b>`,
    null,
    html`<div class="pipeline-flow" role="radiogroup" aria-label="Pipeline">
      ${PIPELINE_KINDS.map(
        (kind, index) =>
          html`${index > 0 ? ARROW : ""}${renderStep(kind, index, steps.find((s) => s.kind === kind), picked, onPick)}`,
      )}
    </div>`,
  );
}
