import './table.css';
import { html, nothing } from 'lit-html';
import { dateStringToFriendly } from '../../utils/date-utils.js';
import { jurisdictionOcdidToPath } from '../../components/ocdid-utils.js';
import { Municipality, SortKey, SortDir } from './municipalities-filter.js';
import { statusChip } from "../../components/status-chip/status-chip.js";
import { openRowLink } from "../../utils/row-link.js";

const SORT_LOOK: Record<SortDir, { arrow: string; ariaSort: string }> = {
  asc: { arrow: '↑', ariaSort: 'ascending' },
  desc: { arrow: '↓', ariaSort: 'descending' },
};

function sortHeaders(sectionLabel: string): { key: SortKey; label: string; class?: string }[] {
  return [
    { key: 'name', label: sectionLabel === 'counties' ? 'County' : 'Municipality' },
    { key: 'status', label: 'Status' },
    { key: 'officials', label: 'Officials', class: 'municipalities-table__officials' },
    { key: 'last_collected', label: 'Last scraped' },
  ];
}

export interface MunicipalitiesTableProps {
  municipalities: Municipality[];
  sectionLabel: string;
  onClearFilters: () => void;
  sortKey: SortKey;
  sortDir: SortDir;
  onSortChange: (key: SortKey) => void;
}

function renderRow(m: Municipality, jurisdictionHref: string) {
  return html`
    <tr
      class="municipalities-table__row row-link${m.needs_review ? ' municipalities-table__row--needs-review' : ''}"
      @click=${openRowLink}
    >
      <td>
        <a href="${jurisdictionHref}" data-row-link>${m.name}</a>
        ${m.needs_review ? html`<span class="chip">Needs review</span>` : ''}
      </td>
      <td>${statusChip(m.status)}</td>
      <td class="municipalities-table__officials">
        ${m.officials_count > 0 ? m.officials_count : html`<span class="municipalities-table__none">none</span>`}
      </td>
      <td>
        ${m.last_collected_at
          ? dateStringToFriendly(m.last_collected_at)
          : html`<span class="municipalities-table__none">never</span>`}
      </td>
    </tr>
  `;
}

function renderSortHeader(
  header: ReturnType<typeof sortHeaders>[number],
  sortKey: SortKey,
  sortDir: SortDir,
  onSortChange: (key: SortKey) => void,
) {
  const active = sortKey === header.key;
  return html`
    <th class=${header.class ?? ''} aria-sort=${active ? SORT_LOOK[sortDir].ariaSort : nothing}>
      <button
        type="button"
        class="municipalities-table__sort-btn${active ? ' municipalities-table__sort-btn--active' : ''}"
        @click=${() => onSortChange(header.key)}
      >
        ${header.label}${active
          ? html`<span aria-hidden="true">${SORT_LOOK[sortDir].arrow}</span>`
          : ''}
      </button>
    </th>
  `;
}

export function renderMunicipalitiesTable({
  municipalities,
  sectionLabel,
  onClearFilters,
  sortKey,
  sortDir,
  onSortChange,
}: MunicipalitiesTableProps) {
  if (municipalities.length === 0) {
    return html`
      <div class="municipalities-table__empty">
        <p>No ${sectionLabel} match your search and filters.</p>
        <button type="button" @click=${onClearFilters}>Clear filters</button>
      </div>
    `;
  }

  return html`
    <div class="municipalities-table__wrapper">
      <table class="municipalities-table">
        <thead>
          <tr>
            ${sortHeaders(sectionLabel).map((h) => renderSortHeader(h, sortKey, sortDir, onSortChange))}
          </tr>
        </thead>
        <tbody>
          ${municipalities.map((m) =>
            renderRow(m, `/${jurisdictionOcdidToPath(m.jurisdiction_ocdid)}`),
          )}
        </tbody>
      </table>
    </div>
  `;
}
