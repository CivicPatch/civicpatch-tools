import { html, nothing } from "lit-html";
import "./report-issue-button.js";

export interface SessionToolsProps {
  hasSession: boolean;
  canDebug: boolean;
  changesetId: string;
  onEnd: () => void;
  onDebug: () => void;
}

// The session's verbs that are not about the card's data, as the sidebar's actions.
export function renderSessionTools({ hasSession, canDebug, changesetId, onEnd, onDebug }: SessionToolsProps) {
  return html`<ul class="rail-actions">
    <li>
      <button class="rail-action review-session__end-btn" @click=${onEnd}>
        <i class="fa-solid fa-xmark" aria-hidden="true"></i><span>${hasSession ? "End session" : "Exit"}</span>
      </button>
    </li>
    ${canDebug
      ? html`<li>
          <button class="rail-action" @click=${onDebug}>
            <i class="fa-solid fa-magnifying-glass" aria-hidden="true"></i><span>Debug</span>
          </button>
        </li>`
      : nothing}
    <li><report-issue-button .changesetId=${changesetId}></report-issue-button></li>
  </ul>`;
}
