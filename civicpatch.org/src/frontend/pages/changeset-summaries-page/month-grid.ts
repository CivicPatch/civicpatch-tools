// A month grid, Monday first: each day shows the pipeline runs started that day, any election and
// any pipeline scheduled to run. A day with something in it is a button that opens its runs under
// its week.

import { html, nothing } from "lit-html";
import { PIPELINE_KINDS, PIPELINE_LABELS, type PipelineKind } from "../../schemas/pipeline-kinds.js";
import { type Election } from "./elections.js";
import {
  longDate,
  monthOf,
  monthWeeks,
  shadePercent,
  totalOf,
  type DayCounts,
} from "./month-model.js";
import { type ScheduledRun } from "./scheduled-runs.js";
import "./day-detail.ts";

const WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const DETAIL_ID = "cs-day-detail";

export interface MonthGridProps {
  month: string;
  today: string;
  counts: Map<string, DayCounts>;
  elections: Election[];
  scheduledRuns: ScheduledRun[];
  openDay: string | null;
  onPick: (day: string | null) => void;
}

const kindLabel = (kind: PipelineKind) => PIPELINE_LABELS[kind].toLowerCase();
const runLabel = (run: ScheduledRun) => kindLabel(run.kind);

function describe(
  day: string,
  counts: DayCounts | undefined,
  elections: Election[],
  runs: ScheduledRun[],
): string {
  const ran = counts && totalOf(counts)
    ? PIPELINE_KINDS.filter((kind) => counts[kind])
        .map((kind) => `${counts[kind]} ${kindLabel(kind)}`)
        .join(", ")
    : "nothing ran";
  const held = elections.length
    ? `; election in ${elections.map((entry) => entry.state.toUpperCase()).join(", ")}`
    : "";
  const scheduled = runs.length
    ? `; scheduled: ${runs.map((run) => `${run.state.toUpperCase()} ${runLabel(run)}`).join(", ")}`
    : "";
  return `${longDate(day)}: ${ran}${held}${scheduled}`;
}

function renderCellBody(
  day: string,
  counts: DayCounts | undefined,
  elections: Election[],
  runs: ScheduledRun[],
) {
  return html`
    <span class="cs-day__date">${Number(day.slice(8))}</span>
    ${elections.map(
      (entry) => html`<span class="chip cs-day__election" title=${entry.note ?? entry.title}
        >${entry.state.toUpperCase()}<span class="cs-day__label"> election</span></span
      >`,
    )}
    ${runs.map(
      (run) => html`<span class="chip cs-day__run"
        >${run.state.toUpperCase()}<span class="cs-day__label"> ${runLabel(run)}</span></span
      >`,
    )}
    <span class="cs-day__counts">
      ${counts
        ? PIPELINE_KINDS.filter((kind) => counts[kind]).map(
            (kind) => html`<span class="cs-day__count"
              ><span class="cs-day__n">${counts[kind]}</span
              ><span class="cs-day__label"> ${kindLabel(kind)}</span></span
            >`,
          )
        : nothing}
    </span>
  `;
}

function renderCell(day: string, props: MonthGridProps) {
  const counts = props.counts.get(day);
  const elections = props.elections.filter((entry) => entry.date === day);
  const runs = props.scheduledRuns.filter((run) => run.day === day);
  const outside = monthOf(day) !== props.month;
  const classes = [
    "cs-day",
    outside ? "cs-day--outside" : "",
    day === props.today ? "cs-day--today" : "",
    day === props.openDay ? "cs-day--open" : "",
  ].join(" ");
  const body = renderCellBody(day, counts, elections, runs);
  const label = describe(day, counts, elections, runs);
  if (outside || (!counts && !elections.length && !runs.length)) {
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
    <civ-calendar-day
      .day=${props.openDay}
      @close=${() => props.onPick(null)}
    ></civ-calendar-day>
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
