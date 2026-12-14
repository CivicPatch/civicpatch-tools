import { html, nothing } from "lit-html";
import "../../issues-page/outcomes/outcomes.css";
import { outcomeGlyph } from "../../issues-page/outcomes/outcome-cell.js";
import { summaryLine, type IssueSummary } from "./issue-summary.js";

export function renderIssuesRail(summary: IssueSummary | null, issuesHref: string) {
  if (!summary) return nothing;
  return html`<section class="rail-section">
    <div class="secnav__group">issues</div>
    <ul class="rail-actions">
      <li>
        <a class="rail-action" href=${issuesHref}>${outcomeGlyph(summary.outcome)}<span>${summaryLine(summary)}</span></a>
      </li>
    </ul>
  </section>`;
}
