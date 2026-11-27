import { html, nothing, type TemplateResult } from "lit-html";
import "./activity-row.css";

// The one row the activity feeds share. Each list picks its columns with --activity-row-columns.
export type ActivityRowTone = "quarantined" | "fresh" | "system";

export interface ActivityRowParts {
  at: string;
  lead: TemplateResult[];
  what: TemplateResult;
  trail: TemplateResult[];
  detail: TemplateResult | typeof nothing;
  tones: ActivityRowTone[];
}

export function activityRowClass(tones: ActivityRowTone[]): string {
  return ["activity-row", ...tones.map((tone) => `activity-row--${tone}`)].join(" ");
}

export function activityRow(parts: ActivityRowParts): TemplateResult {
  return html`
    <div class=${activityRowClass(parts.tones)}>
      <!-- Masked in the visual suite: the time depends on when the run happens. -->
      <span class="activity-row__at" data-visual-volatile>${parts.at}</span>
      ${parts.lead.map((cell) => html`<span class="activity-row__cell">${cell}</span>`)}
      <span class="activity-row__what">${parts.what}</span>
      ${parts.trail.map((cell) => html`<span class="activity-row__cell">${cell}</span>`)}
      ${parts.detail === nothing ? nothing : html`<div class="activity-row__detail">${parts.detail}</div>`}
    </div>
  `;
}

export function activityRowHeader(labels: string[]): TemplateResult {
  return html`<div class="activity-row activity-row--header">
    ${labels.map((label) => html`<span>${label}</span>`)}
  </div>`;
}
