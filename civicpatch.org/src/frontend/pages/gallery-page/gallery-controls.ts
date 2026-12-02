import { useState } from "haunted";
import { html } from "lit-html";
import { renderSegmented, type SegmentedOption } from "../../components/segmented/segmented.js";
import { statusChip } from "../../components/status-chip/status-chip.js";
import { renderSection } from "./gallery-section.js";

const SEGMENTED_OPTIONS: SegmentedOption<string>[] = [
  { value: "all", label: "all" },
  { value: "review", label: "needs review" },
  { value: "stale", label: "stale" },
];

const MAP_STATUSES = ["fresh", "stale", "gap", "untracked"];

export function renderButtons() {
  return renderSection(
    "Buttons",
    html`
      <div class="gallery-page__row">
        <button type="button">Publish</button>
        <button type="button" class="secondary">Save draft</button>
        <button type="button" class="destructive">Close it</button>
        <button type="button" class="btn-ghost">Cancel</button>
        <button type="button" class="btn-sm">Small</button>
        <button type="button" disabled>Re-scrape</button>
      </div>
    `,
  );
}

export function renderFormFields() {
  return renderSection(
    "Form fields",
    html`
      <div class="gallery-page__form">
        <label>Organization name <input type="text" value="Board of County Commissioners" /></label>
        <label>Email <input type="email" value="council@co" aria-invalid="true" /></label>
        <label>Post role
          <select><option>commissioner</option><option>mayor</option></select>
        </label>
        <label>Note <textarea rows="2">As the county writes it.</textarea></label>
        <label><input type="checkbox" checked /> Include vacant posts</label>
      </div>
    `,
  );
}

export function renderSegmentedSection() {
  const [current, setCurrent] = useState("all");
  return renderSection(
    "Segmented",
    renderSegmented<string>("filter", SEGMENTED_OPTIONS, current, (value) => setCurrent(value)),
  );
}

export function renderStatusWords() {
  return renderSection(
    "Status words",
    html`<div class="gallery-page__row">${MAP_STATUSES.map((status) => statusChip(status))}</div>`,
  );
}
