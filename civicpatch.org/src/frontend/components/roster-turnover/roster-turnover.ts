import "./roster-turnover.css";
import { html } from "lit-html";
import { component } from "haunted";
import { turnoverRowClass, type TurnoverRow } from "./turnover-model.js";

// Who the baseline had against who this scrape produced. Drawn in the review
// drawer and on the queue page's PR card — one component so the two cannot
// disagree about which direction is a gain.
type RosterTurnoverHost = HTMLElement & {
  rows: TurnoverRow[];
};

const checkmark = (value: boolean) =>
  value
    ? html`<i class="fa-solid fa-check" style="color: var(--diff-added);"></i>`
    : html`<i class="fa-solid fa-xmark" style="color: var(--diff-removed);"></i>`;

function RosterTurnover(host: RosterTurnoverHost) {
  const { rows = [] } = host;

  if (!rows.length) {
    return html`<p class="roster-turnover__empty">No source comparison for this card.</p>`;
  }

  return html`
    <table class="roster-turnover" role="grid">
      <thead>
        <tr>
          <th>Name</th>
          <th>Last scrape</th>
          <th>This scrape</th>
        </tr>
      </thead>
      <tbody>
        ${rows.map(
          (row) => html`
            <tr class=${turnoverRowClass(row)}>
              <td>${row.name}</td>
              <td>${checkmark(row.in_research)}</td>
              <td>${checkmark(row.in_data)}</td>
            </tr>
          `,
        )}
      </tbody>
    </table>
  `;
}

customElements.define(
  "civ-roster-turnover",
  component(RosterTurnover as unknown as () => unknown, { useShadowDOM: false }),
);
