import "./review-log.css";
import { html } from "lit-html";
import { component, useState } from "haunted";
import { REVIEW_ACTION } from "../review-card/review-action.js";

// Mark, tone and word per entry status; anything else is still in flight.
const ENTRY_LOOK = {
  [REVIEW_ACTION.APPROVED]: { mark: "✓", tone: "done", word: "published" },
  [REVIEW_ACTION.ERROR]: { mark: "✕", tone: "error", word: "failed" },
};
const IN_FLIGHT_LOOK = { mark: "…", tone: "pending", word: "publishing" };

function ReviewLog({ entries = [] }) {
  const [collapsed, setCollapsed] = useState(false);

  if (!entries.length) return null;

  const inFlight = entries.filter((e) => e.status === REVIEW_ACTION.APPROVING).length;

  return html`
    <div class="review-log">
      <div class="review-log__header">
        <span class="review-log__title">approving</span>
        <span class="review-log__count">${inFlight} in progress</span>
        <button
          class="review-log__toggle"
          @click=${() => setCollapsed((c) => !c)}
        >${collapsed ? "show" : "hide"}</button>
      </div>
      ${collapsed ? null : html`
        <ul class="review-log__list">
          ${entries.map((e) => {
            const look = ENTRY_LOOK[e.status] ?? IN_FLIGHT_LOOK;
            return html`
              <li class="review-log__item review-log__item--${look.tone}">
                <span class="review-log__status" aria-hidden="true">${look.mark}</span>
                <span class="review-log__name">${e.jurisdiction_name}</span>
                <span class="review-log__word">${look.word}</span>
              </li>
            `;
          })}
        </ul>
      `}
    </div>
  `;
}

customElements.define("civ-review-log", component(ReviewLog, { useShadowDOM: false }));
