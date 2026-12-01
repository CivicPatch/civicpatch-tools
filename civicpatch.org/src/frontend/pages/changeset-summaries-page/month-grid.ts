// A month grid, Monday first: each day shows its changesets by outcome and any election that day.
// A day with something in it is a button that opens its changesets under its week.

import { html, nothing } from "lit-html";
import { keyed } from "lit-html/directives/keyed.js";
import {
  CHANGESET_OUTCOMES,
  CHANGESET_OUTCOME_LABELS,
} from "../../schemas/changeset-outcome.js";
import { type Election } from "./elections.js";
import {
  longDate,
  monthOf,
  monthWeeks,
  shadePercent,
  totalOf,
  type DayCounts,
} from "./month-model.js";
import "./day-detail.ts";

const WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const DETAIL_ID = "cs-day-detail";

export interface MonthGridProps {
  month: string;
  today: string;
  state: string | null;
  counts: Map<string, DayCounts>;
  elections: Election[];
  openDay: string | null;
  onPick: (day: string | null) => void;
}

function describe(day: string, counts: DayCounts | undefined, elections: Election[]): string {
  const ran = counts && totalOf(counts)
    ? CHANGESET_OUTCOMES.filter((outcome) => counts[outcome])
        .map((outcome) => `${counts[outcome]} ${CHANGESET_OUTCOME_LABELS[outcome]}`)
        .join(", ")
    : "nothing ran";
  const held = elections.length
    ? `; election in ${elections.map((entry) => entry.state.toUpperCase()).join(", ")}`
    : "";
  return `${longDate(day)}: ${ran}${held}`;
}

function renderCellBody(day: string, counts: DayCounts | undefined, elections: Election[]) {
  return html`
    <span class="cs-day__date">${Number(day.slice(8))}</span>
    ${elections.map(
      (entry) => html`<span class="chip cs-day__election" title=${entry.note ?? entry.title}
        >${entry.state.toUpperCase()}<span class="cs-day__label"> election</span></span
      >`,
    )}
    <span class="cs-day__counts">
      ${counts
        ? CHANGESET_OUTCOMES.filter((outcome) => counts[outcome]).map(
            (outcome) => html`<span class="cs-outcome cs-outcome--${outcome}"
              ><span class="cs-day__n">${counts[outcome]}</span
              ><span class="cs-day__label"> ${CHANGESET_OUTCOME_LABELS[outcome]}</span></span
            >`,
          )
        : nothing}
    </span>
  `;
}

function renderCell(day: string, props: MonthGridProps) {
  const counts = props.counts.get(day);
  const elections = props.elections.filter(
    (entry) => entry.date === day && (props.state === null || entry.state === props.state),
  );
  const outside = monthOf(day) !== props.month;
  const classes = [
    "cs-day",
    outside ? "cs-day--outside" : "",
    day === props.today ? "cs-day--today" : "",
    day === props.openDay ? "cs-day--open" : "",
  ].join(" ");
  const body = renderCellBody(day, counts, elections);
  const label = describe(day, counts, elections);
  if (outside || (!counts && !elections.length)) {
    return html`<div class=${classes} aria-label=${label}>${body}</div>`;
  }
  const isOpen = day === props.openDay;
  const shade = counts ? shadePercent(totalOf(counts)) : 0;
  return html`<button
    type="button"
    class=${classes}
    style="--cs-shade: ${shade}%"
    aria-label=${label}
    aria-expanded=${isOpen ? "true" : "false"}
    aria-controls=${DETAIL_ID}
    @click=${() => props.onPick(isOpen ? null : day)}
  >
    ${body}
  </button>`;
}

function renderDetail(props: MonthGridProps) {
  return html`<div class="cs-grid__detail" id=${DETAIL_ID}>
    ${keyed(
      `${props.openDay}|${props.state}`,
      html`<civ-calendar-day
        .day=${props.openDay}
        .state=${props.state}
        @close=${() => props.onPick(null)}
      ></civ-calendar-day>`,
    )}
  </div>`;
}

export function renderMonthGrid(props: MonthGridProps) {
  return html`<div class="cs-grid">
    ${WEEKDAYS.map((weekday) => html`<span class="cs-grid__weekday">${weekday}</span>`)}
    ${monthWeeks(props.month).map(
      (week) => html`${week.map((day) => renderCell(day, props))}${props.openDay &&
        week.includes(props.openDay)
          ? renderDetail(props)
          : nothing}`,
    )}
  </div>`;
}
