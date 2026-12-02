import { html } from "lit-html";
import "./state-summary.css";
import "../../components/verify-cta/verify-cta.ts";
import { municipalitiesUrl } from "../municipalities-page/municipalities-routes.js";
import type { DashboardState } from "./coverage-by-state-model.js";
import { neverChecked, regionState, type RegionState } from "./state-regions-model.js";

interface StateSummaryProps {
  state: string;
  statesData: Record<string, DashboardState>;
  toReview: number;
  hasActiveSession: boolean;
  onClear: () => void;
}

const SEGMENTS = [
  { key: "fresh", label: "up to date", count: (s: RegionState) => s.fresh },
  { key: "stale", label: "stale", count: (s: RegionState) => s.stale },
  { key: "never", label: "never checked", count: neverChecked },
] as const;

const share = (part: number, whole: number) => (whole ? (part / whole) * 100 : 0);

function renderBar(summary: RegionState) {
  return html`<div class="state-summary__bar" aria-hidden="true">
    ${SEGMENTS.map(
    (segment) => html`<span
        class="state-summary__segment state-summary__segment--${segment.key}"
        style="width: ${share(segment.count(summary), summary.known)}%"
      ></span>`,
  )}
  </div>`;
}

// The picked state in the home's centre: the same numbers as the signed-out home's percent popup,
// then review for it and the way to its own page. The home lists no places; the state page does.
export function renderStateSummary({ state, statesData, toReview, hasActiveSession, onClear }: StateSummaryProps) {
  const summary = regionState(state, statesData);
  const name = summary.name.toLowerCase();
  return html`<section class="state-summary" aria-labelledby="state-summary-title">
    <button type="button" class="state-summary__clear" @click=${onClear}>all states</button>
    <h1 id="state-summary-title">${name}</h1>
    <dl>
      <dt>places</dt><dd>${summary.known}</dd>
      ${SEGMENTS.map(
    (segment) => html`<dt class="state-summary__key state-summary__key--${segment.key}">${segment.label}</dt>
          <dd>${segment.count(summary)}</dd>`,
  )}
    </dl>
    ${renderBar(summary)}
    <div class="state-summary__actions">
      <civ-verify-cta .toReviewCount=${toReview} .state=${state} .hasActiveSession=${hasActiveSession}></civ-verify-cta>
      <a href=${municipalitiesUrl(state)}>${name}</a>
    </div>
  </section>`;
}
