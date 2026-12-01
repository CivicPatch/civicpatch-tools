// What is waiting on a reviewer in each state, oldest first, with the state's hand edits beside it.
// A row narrows the calendar to its state.

import { html } from "lit-html";
import { openRowLink } from "../../utils/row-link.js";

export interface StateRollup {
  state: string;
  running: number;
  to_review: number;
  oldest_days: number;
  published: number;
  dismissed: number;
  failed_runs: number;
  roster_edits: number;
  last_run_at: string | null;
}

// A queue is not a problem because it is deep; it is a problem because something in it is old.
const STALE_DAYS = 7;

// States with nothing waiting and no hand edits have nothing to say here.
export function waitingRows(rollup: StateRollup[]): StateRollup[] {
  return rollup
    .filter((row) => row.to_review > 0 || row.roster_edits > 0)
    .sort(
      (a, b) =>
        b.oldest_days - a.oldest_days ||
        b.to_review - a.to_review ||
        a.state.localeCompare(b.state),
    );
}

function renderRow(row: StateRollup, picked: string | null, hrefFor: (state: string) => string) {
  const stale = row.oldest_days >= STALE_DAYS;
  return html`<tr class="row-link ${row.state === picked ? "cs-waiting__row--on" : ""}" @click=${openRowLink}>
    <td><a href=${hrefFor(row.state)} data-row-link>${row.state.toUpperCase()}</a></td>
    <td class="cs-number ${stale ? "cs-waiting__count--stale" : ""}">${row.to_review || "none"}</td>
    <td class="cs-number">${row.to_review ? `${row.oldest_days} days` : ""}</td>
    <td class="cs-number">${row.roster_edits}</td>
  </tr>`;
}

export function renderWaitingByState(
  rollup: StateRollup[],
  picked: string | null,
  hrefFor: (state: string) => string,
  windowDays: number,
) {
  const rows = waitingRows(rollup);
  if (!rows.length) return html`<p class="cs-note">Nothing is waiting on a reviewer.</p>`;
  return html`<table class="cs-waiting" aria-label="waiting by state">
      <thead>
        <tr>
          <th>state</th>
          <th class="cs-number">to review</th>
          <th class="cs-number">oldest</th>
          <th class="cs-number">roster edits, ${windowDays} days</th>
        </tr>
      </thead>
      <tbody>${rows.map((row) => renderRow(row, picked, hrefFor))}</tbody>
    </table>
    <p class="cs-note">Red once the oldest waiting changeset is ${STALE_DAYS} days old.</p>`;
}
