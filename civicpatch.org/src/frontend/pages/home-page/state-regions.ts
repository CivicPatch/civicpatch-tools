import { html } from "lit-html";
import "./state-regions.css";
import { municipalitiesUrl } from "../municipalities-page/municipalities-routes.js";
import type { DashboardState } from "../../components/progress-dashboard/dashboard-state.js";
import {
  checkedShare,
  isTracked,
  lastScrapedLabel,
  neverChecked,
  regions,
  type Region,
  type RegionState,
} from "./state-regions-model.js";

// Long enough to cross the gap from the percent to its popover without it closing.
const HOVER_CLOSE_DELAY_MS = 200;

let closeTimer: number | undefined;

const popoverId = (code: string) => `state-numbers-${code}`;

function cancelClose() {
  window.clearTimeout(closeTimer);
}

// `source` makes the button the popover's anchor, as a click through popovertarget does; without it
// position-area has nothing to place against and the popover lands at the window's edge.
function openNumbers(code: string, source: HTMLElement) {
  cancelClose();
  const popover = document.getElementById(popoverId(code));
  if (popover && !popover.matches(":popover-open")) popover.showPopover({ source });
}

function closeNumbersSoon(code: string) {
  closeTimer = window.setTimeout(
    () => document.getElementById(popoverId(code))?.hidePopover(),
    HOVER_CLOSE_DELAY_MS,
  );
}

// "show", not toggle: a click right after the hover opened it must not close it again.
function renderTracked(state: RegionState) {
  return html`<li class="state-regions__state">
    <a href=${municipalitiesUrl(state.code)}>${state.name}</a>
    <button
      type="button"
      class="state-regions__share"
      popovertarget=${popoverId(state.code)}
      popovertargetaction="show"
      aria-label="${state.name}: ${checkedShare(state)} of places checked, show the numbers"
      @mouseenter=${(e: MouseEvent) => openNumbers(state.code, e.currentTarget as HTMLElement)}
      @mouseleave=${() => closeNumbersSoon(state.code)}
    >
      ${checkedShare(state)}
    </button>
    <div
      popover
      id=${popoverId(state.code)}
      class="state-regions__numbers"
      @mouseenter=${cancelClose}
      @mouseleave=${() => closeNumbersSoon(state.code)}
    >
      <b>${state.name}</b>
      <dl>
        <dt>localities</dt><dd>${state.localities}</dd>
        <dt>counties</dt><dd>${state.counties}</dd>
        <dt>up to date</dt><dd>${state.fresh}</dd>
        <dt>stale</dt><dd>${state.stale}</dd>
        <dt>never checked</dt><dd>${neverChecked(state)}</dd>
        <dt>last scraped</dt><dd>${lastScrapedLabel(state)}</dd>
      </dl>
      <a href=${municipalitiesUrl(state.code)}>browse ${state.name} »</a>
    </div>
  </li>`;
}

function renderState(state: RegionState) {
  return isTracked(state)
    ? renderTracked(state)
    : html`<li class="state-regions__state state-regions__state--untracked">${state.name}</li>`;
}

function renderRegion(region: Region) {
  return html`<section class="state-regions__region" aria-labelledby="region-${region.name}">
    <h3 id="region-${region.name}">${region.name}</h3>
    <ul>${region.states.map(renderState)}</ul>
  </section>`;
}

export function renderStateRegions(statesData: Record<string, DashboardState>) {
  return html`<section class="state-regions" aria-labelledby="state-regions-title">
    <div class="state-regions__head">
      <h2 id="state-regions-title">browse by state</h2>
      <span class="state-regions__legend">% of places checked, grey: not tracked</span>
    </div>
    <div class="state-regions__grid">${regions(statesData).map(renderRegion)}</div>
  </section>`;
}
