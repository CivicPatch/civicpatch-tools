import { html } from "lit-html";
import { STATUS_LABELS } from "../progress-dashboard/status-segments.js";
import "./status-chip.css";

// Word plus colour, no fill or box: the demo's status words (components.css `.st`).
export function statusChip(status: string) {
  return html`<span class="status-word" style="color:var(--status-${status})"
    >${STATUS_LABELS[status] ?? status}</span
  >`;
}
