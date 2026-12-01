import "./controls.css";
import { html } from "lit-html";
import {
  STATUS_ORDER,
  STATUS_LABELS,
} from "../../components/progress-dashboard/status-segments.js";
import { renderSegmented } from "../../components/segmented/segmented.js";
import { STATUS_FILTER_ALL } from "./municipalities-filter.js";

export interface ControlsProps {
  query: string;
  onQueryChange: (value: string) => void;
  status: string;
  onStatusChange: (status: string) => void;
  statusPillCounts: Record<string, number>;
  needsReviewOnly: boolean;
  onNeedsReviewToggle: () => void;
  needsReviewCount: number;
  sectionLabel: string;
}

const optionLabel = (label: string, count: number | undefined) =>
  html`${label} <span class="municipalities-controls__count">${count ?? 0}</span>`;

export function renderControls({
  query,
  onQueryChange,
  status,
  onStatusChange,
  statusPillCounts,
  needsReviewOnly,
  onNeedsReviewToggle,
  needsReviewCount,
  sectionLabel,
}: ControlsProps) {
  const statusOptions = [
    { value: STATUS_FILTER_ALL, label: optionLabel("All", statusPillCounts.all) },
    ...STATUS_ORDER.map((key) => ({
      value: key,
      label: optionLabel(STATUS_LABELS[key], statusPillCounts[key]),
    })),
  ];

  return html`
    <div class="municipalities-controls">
      <input
        type="search"
        class="municipalities-controls__search"
        placeholder="Search ${sectionLabel}…"
        aria-label="Search ${sectionLabel}"
        .value=${query}
        @input=${(e: Event) =>
          onQueryChange((e.target as HTMLInputElement).value)}
      />
      ${renderSegmented<string>("Status", statusOptions, status, onStatusChange)}
      <label class="municipalities-controls__checkbox">
        <input
          type="checkbox"
          .checked=${needsReviewOnly}
          @change=${onNeedsReviewToggle}
        />
        Needs review
        <span class="municipalities-controls__count">${needsReviewCount}</span>
      </label>
    </div>
  `;
}
