// The roster's date: the picker under the title, the sidebar's change list, and "changed since".
// Pure renders; the page owns the date and passes `onPick`.

import { html, nothing } from "lit-html";
import "./roster-as-of.css";
import type { MembershipPeriod } from "../../schemas/membership-period.js";
import { formatDay } from "../../utils/day-format.js";
import { personUrl } from "../person-page/person-routes.js";
import { asOfHref } from "./as-of-url.js";
import {
  countsText,
  totalCounts,
  type ChangeDay,
  type EmptyPost,
  type RosterMark,
} from "./roster-history-model.js";

const AS_OF_INPUT_ID = "roster-as-of";

export interface AsOfControlProps {
  asOf: string;
  today: string;
  first: string;
  pathname: string;
  onPick: (day: string) => void;
}

const pickFromLink = (onPick: (day: string) => void, day: string) => (event: MouseEvent) => {
  event.preventDefault();
  onPick(day);
};

export function renderAsOfControl({ asOf, today, first, pathname, onPick }: AsOfControlProps) {
  const isPast = asOf < today;
  const handleChange = (event: Event) => onPick((event.target as HTMLInputElement).value);
  return html`<div class="roster-as-of">
      <label class="jurisdiction-section__meta" for=${AS_OF_INPUT_ID}>roster as of</label>
      <input
        id=${AS_OF_INPUT_ID}
        class="roster-as-of__input"
        type="date"
        min=${first}
        max=${today}
        .value=${asOf}
        @change=${handleChange}
      />
      ${isPast
        ? html`<a class="roster-as-of__aside" href=${pathname} @click=${pickFromLink(onPick, today)}>back to today</a>`
        : html`<span class="roster-as-of__aside jurisdiction-section__meta">today</span>`}
    </div>
    ${isPast
      ? nothing
      : html`<p class="roster-as-of__note">
          pick an earlier date to see who was listed then. records start ${formatDay(first)}.
        </p>`}`;
}

export interface RosterMarksProps {
  marks: RosterMark[];
  asOf: string;
  today: string;
  pathname: string;
  onPick: (day: string) => void;
}

export function renderRosterMarks({ marks, asOf, today, pathname, onPick }: RosterMarksProps) {
  return html`<ul class="roster-marks">
    ${marks.map((mark) => {
      const label = mark.day === today ? "today" : formatDay(mark.day);
      return html`<li class="roster-marks__item">
        ${mark.day === asOf
          ? html`<strong aria-current="date">${label}</strong>`
          : html`<a href=${asOfHref(pathname, mark.day, today)} @click=${pickFromLink(onPick, mark.day)}>${label}</a>`}
        <span class="jurisdiction-section__meta">${mark.summary}</span>
      </li>`;
    })}
  </ul>`;
}

const personLink = (period: MembershipPeriod) =>
  html`<a class="roster-changes__name" href=${personUrl(period.person_id)}>${period.person_name}</a>`;

function renderChangeLine(kind: string, periods: MembershipPeriod[], organizationName: string) {
  if (!periods.length) return nothing;
  return html`<div class="roster-changes__line">
    <span class="roster-changes__kind jurisdiction-section__meta">${kind}</span>
    <span class="roster-changes__organization">${organizationName}</span>
    <ul class="roster-changes__people">
      ${periods.map(
        (period) => html`<li>${personLink(period)} <span class="jurisdiction-section__meta">${period.post_label}</span></li>`,
      )}
    </ul>
  </div>`;
}

export function renderChangesSince(asOf: string, days: ChangeDay[]) {
  const counts = totalCounts(days);
  return html`<details class="roster-changes">
    <summary class="roster-changes__summary">
      <h2 class="roster-changes__title">changed since ${formatDay(asOf)}</h2>
      <span class="jurisdiction-section__meta">${countsText(counts)}</span>
    </summary>
    ${days.length
      ? days.map(
          (day) => html`<div class="roster-changes__day">
            <span class="roster-changes__date">${formatDay(day.day)}</span>
            <div class="roster-changes__lines">
              ${day.organizations.map(
                (entry) => html`${renderChangeLine("no longer listed", entry.left, entry.organization_name)}
                ${renderChangeLine("added", entry.added, entry.organization_name)}`,
              )}
            </div>
          </div>`,
        )
      : html`<p class="jurisdiction-section__meta">no changes between then and today.</p>`}
  </details>`;
}

export function renderEmptyPost(post: EmptyPost) {
  return html`<section class="rgroup">
    <h3 class="rgrouphead">${post.post_label}</h3>
    <p class="roster-empty-post">
      no one listed on this date${post.next
        ? html`. then ${personLink(post.next)}, from ${formatDay(post.next.opened_on)}`
        : nothing}
    </p>
  </section>`;
}
