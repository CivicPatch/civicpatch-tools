import { html, TemplateResult } from "lit-html";
import { jurisdictionOcdidToPath } from "../../components/ocdid-utils.js";
import { INLINE_DETAIL_OWNER } from "../../components/inline-detail/inline-detail.js";
import { openRowLink } from "../../utils/row-link.js";
import { formatDate } from "./utils.js";
import type { IssueListRow } from "../../schemas/issues.js";

export const PENDING = "pending";

export type Issue = IssueListRow;

export type RowHandlers = {
  cells: (issue: Issue) => TemplateResult;
  isSelected: (issue: Issue) => boolean;
  onSelect: (issue: Issue) => void;
  onFlag: (issue: Issue, isFlagged: boolean) => void;
  isOpen: (issue: Issue) => boolean;
  onDetails: (issue: Issue) => void;
  onDismiss: (issue: Issue) => void;
};

export function JurisdictionCell(issue: Issue) {
  return html`
    <td class="issues-page__issue-jurisdictions">
      ${issue.jurisdictions?.length === 1
        ? html`
          <span class="issues-page__state-badge">${issue.jurisdictions[0].state.toLowerCase()}</span>
          <a href="/${jurisdictionOcdidToPath(issue.jurisdictions[0].jurisdiction_ocdid)}" target="_blank" rel="noopener noreferrer">${issue.jurisdictions[0].name}</a>
        `
        : (issue.states || []).map((s) => html`<span class="issues-page__state-badge">${s.toLowerCase()}</span>`)}
    </td>
  `;
}

// Only pending rows are selectable or dismissable — the rest are archive.
export function IssueRow(issue: Issue, handlers: RowHandlers) {
  const isPending = issue.status === PENDING;
  const isOpen = handlers.isOpen(issue);
  const rowClasses = [
    issue.is_flagged ? "issues-page__issue-row--flagged" : "",
    isOpen ? INLINE_DETAIL_OWNER : "",
    "row-link",
  ];
  return html`
    <tr class=${rowClasses.join(" ").trim()} @click=${openRowLink}>
      <td class="issues-page__issue-select">
        ${isPending
          ? html`<label class="issues-page__pick">
              <input
                class="visually-hidden"
                type="checkbox"
                .checked=${handlers.isSelected(issue)}
                @change=${() => handlers.onSelect(issue)}
                aria-label="Select issue"
              />
            </label>`
          : null}
      </td>
      ${handlers.cells(issue)}
      <td class="issues-page__issue-flag">
        <label class="issues-page__pick issues-page__flag-label">
          <input
            class="visually-hidden"
            type="checkbox"
            .checked=${!!issue.is_flagged}
            @change=${(e: Event) => handlers.onFlag(issue, (e.target as HTMLInputElement).checked)}
          />
          flag
        </label>
      </td>
      <!-- Masked in the visual suite: seeded with NOW(), so it renders the day
           the run happens on and would rot the baseline overnight. -->
      <td class="issues-page__issue-date" data-visual-volatile>${formatDate(issue.created_at)}</td>
      <td>
        <div class="issues-page__issue-actions">
          <button class="issues-page__row-action" data-row-link aria-expanded=${isOpen ? "true" : "false"} @click=${() => handlers.onDetails(issue)}>Details</button>
          ${isPending
            ? html`<button class="issues-page__row-action issues-page__row-action--danger" @click=${() => handlers.onDismiss(issue)}>Dismiss</button>`
            : null}
        </div>
      </td>
    </tr>
  `;
}
