// Pipeline runs across every state: a month of what each pipeline ran each day, and what is
// scheduled to run.

import { component, useEffect, useState } from "haunted";
import { html, nothing } from "lit-html";
import "./changeset-summaries.css";
import {
  fetchElections,
  fetchRunCalendarMonth,
  fetchScheduledRuns,
  fetchStateRollup,
} from "../../api.js";
import {
  SectionNav,
  SectionNavGroup,
  CURRENT_ITEM,
} from "../../components/section-nav/index.js";
import { pane } from "../../components/panel/pane.js";
import { PIPELINE_KINDS, PIPELINE_LABELS } from "../../schemas/pipeline-kinds.js";
import { type Election } from "./elections.js";
import { renderMonthGrid } from "./month-grid.js";
import {
  countsByDay,
  isoDay,
  monthLabel,
  railMonths,
  sumCounts,
  totalOf,
  type DayCounts,
  type RunCalendarDay,
} from "./month-model.js";
import { calendarHref, parseCalendarParams } from "./url-params.js";
import { type ScheduledRun } from "./scheduled-runs.js";

const WINDOW_DAYS = 30;

interface StateRollup {
  state: string;
  running: number;
  to_review: number;
  oldest_days: number;
  published: number;
  dismissed: number;
  failed_runs: number;
  roster_edits: number;
  last_run_at: string | null;
}

const todayUtc = () => isoDay(Date.now());

function renderLegend(totals: DayCounts) {
  return html`<p class="cs-legend">
    ${PIPELINE_KINDS.map(
      (kind) => html`<span>${PIPELINE_LABELS[kind].toLowerCase()} ${totals[kind]}</span>`,
    )}
    <span class="cs-note">a day's shade is its volume</span>
  </p>`;
}

// Live, not windowed: a run started before the window is still running.
function renderRunning(rollup: StateRollup[]) {
  const live = rollup.filter((row) => row.running);
  if (!live.length) return nothing;
  const total = live.reduce((n, row) => n + row.running, 0);
  return html`<p class="cs-running">
    <span class="cs-running__n">${total}</span>
    jurisdiction${total === 1 ? "" : "s"} scraping now:
    ${live.map((row) => `${row.state.toUpperCase()} ${row.running}`).join(", ")}
  </p>`;
}

function CivChangesetSummaries() {
  const today = todayUtc();
  const [params] = useState(() => parseCalendarParams(window.location.search, today));
  const [openDay, setOpenDay] = useState<string | null>(params.day);
  const [rollup, setRollup] = useState<StateRollup[] | null>(null);
  const [days, setDays] = useState<RunCalendarDay[] | null>(null);
  const [elections, setElections] = useState<Election[]>([]);
  const [scheduledRuns, setScheduledRuns] = useState<ScheduledRun[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([fetchStateRollup(WINDOW_DAYS), fetchRunCalendarMonth(params.month)])
      .then(([states, month]: [StateRollup[], RunCalendarDay[]]) => {
        setRollup(states);
        setDays(month);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  // Its own fetch and its own failure: a broken elections.yaml only loses the election chips.
  useEffect(() => {
    fetchElections()
      .then(setElections)
      .catch(() => setElections([]));
  }, []);

  // Likewise: a failed read only loses the schedule chips.
  useEffect(() => {
    fetchScheduledRuns(params.month)
      .then(setScheduledRuns)
      .catch(() => setScheduledRuns([]));
  }, []);

  // replaceState: opening a day is not a page to come back to with Back.
  const handlePick = (day: string | null) => {
    setOpenDay(day);
    window.history.replaceState({}, "", calendarHref({ ...params, day }, today));
  };

  const hrefFor = (month: string) => calendarHref({ month, day: null }, today);
  const currentHref = calendarHref({ ...params, day: null }, today);
  const months = railMonths(today, elections.map((entry) => entry.date)).map((month) => ({
    label: monthLabel(month),
    href: hrefFor(month),
  }));
  const rail = SectionNav(
    "activity",
    SectionNavGroup("months", months, currentHref, CURRENT_ITEM),
  );

  const counts = countsByDay(days ?? []);
  const totals = sumCounts(counts.values());
  const body = error
    ? html`<p class="cs-note">${error}</p>`
    : rollup === null || days === null
      ? html`<p class="cs-note">Loading…</p>`
      : html`
          ${pane(
            html`<b>${monthLabel(params.month)}</b>
              <span class="pane__title-right">${totalOf(totals)} runs</span>`,
            null,
            html`${renderLegend(totals)} ${renderRunning(rollup)}
            ${renderMonthGrid({
              month: params.month,
              today,
              counts,
              elections,
              scheduledRuns,
              openDay,
              onPick: handlePick,
            })}`,
          )}
        `;

  return html`
    <div class="cs-page page-content" data-layout="mux">
      <div class="page-head">
        <h1 class="page-head__title">Pipeline runs</h1>
      </div>
      <div class="sectioned">
        <div class="sectioned__rail">${rail}</div>
        <div class="secbody">${body}</div>
      </div>
    </div>
  `;
}

customElements.define(
  "civ-changeset-summaries",
  component(CivChangesetSummaries as any, { useShadowDOM: false }),
);
