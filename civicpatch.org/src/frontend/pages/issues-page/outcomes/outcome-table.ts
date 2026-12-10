// Jurisdictions by pipeline, one row each: the matrix, and the flow's list once an issue or a step is picked.

import { html, nothing } from "lit-html";
import { jurisdictionOcdidToPath } from "../../../components/ocdid-utils.js";
import { PIPELINE_LABELS } from "../../../schemas/pipeline-kinds.js";
import { cellLine, cellTitle, outcomeGlyph, runLine } from "./outcome-cell.js";
import type { JurisdictionPipelines, PipelineCell } from "./outcomes-model.js";

function renderCell(
  row: JurisdictionPipelines,
  cell: PipelineCell,
  now: Date,
  onSelect: (ocdid: string) => void,
) {
  return html`<td class="outcome-table__cell">
    <button type="button" class="outcome-table__cell-button" title=${cellTitle(cell)} @click=${() => onSelect(row.jurisdiction_ocdid)}>
      <span class="outcome-line">${outcomeGlyph(cell.outcome)}${cellLine(cell)}</span>
      ${runLine(cell, now)}
    </button>
  </td>`;
}

export function renderOutcomeTable(
  rows: JurisdictionPipelines[],
  selected: string | null,
  onSelect: (ocdid: string) => void,
) {
  if (!rows.length) return html`<p class="outcomes__empty">No jurisdictions match.</p>`;
  const now = new Date();
  return html`<div class="outcome-table__scroll">
    <table class="outcome-table">
      <thead>
        <tr>
          <th scope="col">jurisdiction</th>
          ${rows[0].cells.map((cell, index) => html`<th scope="col">${index + 1}. ${PIPELINE_LABELS[cell.kind].toLowerCase()}</th>`)}
        </tr>
      </thead>
      <tbody>
        ${rows.map(
          (row) => html`<tr class=${row.jurisdiction_ocdid === selected ? "outcome-table__row--picked" : nothing}>
            <th scope="row" class="outcome-table__who">
              <a href="/${jurisdictionOcdidToPath(row.jurisdiction_ocdid)}">${row.jurisdiction_name}</a>
              <span class="outcome-table__state">${row.state}</span>
            </th>
            ${row.cells.map((cell) => renderCell(row, cell, now, onSelect))}
          </tr>`,
        )}
      </tbody>
    </table>
  </div>`;
}
