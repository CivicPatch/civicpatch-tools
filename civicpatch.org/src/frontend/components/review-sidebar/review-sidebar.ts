import "./review-sidebar.css";
import "../roster-turnover/roster-turnover.js";
import { html } from "lit-html";
import { component } from "haunted";
import { isChecked, type IssueChecks } from "../review/issue-checks.js";
import { type Issue } from "../fields/field-model.js";
import { checkedCount } from "./sidebar-model.js";
import { hasPriorScrape, type TurnoverRow } from "../roster-turnover/turnover-model.js";

// The card's checklist, in the review session's left rail. A tick is personal
// progress in this browser — never a team signal — which is why the note under
// the list says so and why ticking stays available on a read-only card (§8.3).
const TOGGLE_ISSUE_EVENT = "toggle-issue";

type ReviewSidebarHost = HTMLElement & {
  issues: Issue[];
  checks: IssueChecks;
  turnover: TurnoverRow[];
};

function ReviewSidebar(host: ReviewSidebarHost) {
  const { issues = [], checks = {}, turnover = [] } = host;

  const handleToggle = (issue: Issue) =>
    host.dispatchEvent(
      new CustomEvent(TOGGLE_ISSUE_EVENT, { detail: { issue }, bubbles: true, composed: true }),
    );

  const done = checkedCount(issues, checks);

  const checklistSection = () =>
    issues.length
      ? html`
          <ul class="review-sidebar__list">
            ${issues.map((issue) => {
              const ticked = isChecked(checks, issue);
              return html`
                <li class="review-sidebar__item ${ticked ? "review-sidebar__item--done" : ""}">
                  <label>
                    <input type="checkbox" .checked=${ticked} @change=${() => handleToggle(issue)} />
                    <span>${issue.message}</span>
                  </label>
                </li>
              `;
            })}
          </ul>
          <p class="review-sidebar__privacy">Only you can see these ticks.</p>
        `
      : html`<p class="review-sidebar__empty">Nothing flagged on this card.</p>`;

  return html`
    <aside class="review-sidebar" aria-label="Checklist">
      <div class="review-sidebar__head">
        <h4 class="review-sidebar__title">
          Checklist <span class="review-sidebar__count">${done}/${issues.length}</span>
        </h4>
      </div>
      <div class="review-sidebar__body">
        <!-- The ticks are the panel's subject, so they carry no heading of
             their own — the head names them. By source is a second thing, and
             gets one. -->
        ${checklistSection()}
        <section class="review-sidebar__section">
          <h5 class="review-sidebar__section-title">Since last scrape</h5>
          ${hasPriorScrape(turnover)
            ? ""
            : html`<p class="review-sidebar__note">No previous scrape to compare against.</p>`}
          <civ-roster-turnover .rows=${turnover}></civ-roster-turnover>
        </section>
      </div>
    </aside>
  `;
}

customElements.define(
  "review-sidebar",
  component(ReviewSidebar as unknown as () => unknown, { useShadowDOM: false }),
);
