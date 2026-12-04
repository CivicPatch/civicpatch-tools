import { html } from "lit-html";
import "../../components/panel/panel.css";
import "./coverage-by-state.css";
import { stateNameForCode } from "../../components/ocdid-utils.js";
import type { DashboardState } from "../../components/progress-dashboard/dashboard-state.js";
import { sortedRows } from "./coverage-by-state-model.js";
import { pane } from "../../components/panel/pane.js";

// The list's first row: picking it clears the state, as the map's reset does.
const ALL_STATES = "";

export function renderCoverageByState({
  statesData,
  onSelectState,
  selectedState,
  isLoggedIn,
}: {
  statesData: Record<string, DashboardState>;
  onSelectState: (stateCode: string) => void;
  selectedState: string;
  isLoggedIn: boolean;
}) {
  const rows = sortedRows(statesData);
  if (rows.length === 0) return "";

  return html`
    ${pane(
      html`<b>coverage by state</b>
        <span class="coverage-by-state__legend">
          <span class="coverage-by-state__swatch coverage-by-state__swatch--fresh"></span>fresh
          <span class="coverage-by-state__swatch coverage-by-state__swatch--stale"></span>stale
        </span>`,
      null,
      html`<div class="coverage-by-state__list">
        <button
          type="button"
          class="coverage-by-state__row ${selectedState === ALL_STATES
            ? "coverage-by-state__row--selected"
            : ""}"
          aria-current=${selectedState === ALL_STATES ? "true" : "false"}
          @click=${() => onSelectState(ALL_STATES)}
        >
          <span class="coverage-by-state__name">all states</span>
        </button>
        ${rows.map(
          (row) => html`
            <button
              type="button"
              class="coverage-by-state__row ${row.code === selectedState
                ? "coverage-by-state__row--selected"
                : ""}"
              aria-current=${row.code === selectedState ? "true" : "false"}
              @click=${() => onSelectState(row.code)}
            >
              <span class="coverage-by-state__name"
                >${stateNameForCode(row.code)}</span
              >
              ${isLoggedIn && row.needsReview > 0
                ? html`<span class="coverage-by-state__count"
                    >${row.needsReview} needs review</span
                  >`
                : ""}
              <span class="coverage-by-state__bar">
                <i
                  class="coverage-by-state__segment coverage-by-state__segment--fresh"
                  style="width:${(row.fresh / row.known) * 100}%"
                ></i>
                <i
                  class="coverage-by-state__segment coverage-by-state__segment--stale"
                  style="width:${(row.stale / row.known) * 100}%"
                ></i>
              </span>
            </button>
          `,
        )}
      </div>`,
      undefined,
      undefined,
      "coverage-by-state",
    )}
  `;
}
