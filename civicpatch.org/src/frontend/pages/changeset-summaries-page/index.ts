// Changeset activity across every state, for maintainers and up: a month of what ran each day and
// what came of it, and what is waiting on a reviewer in each state.
//
// Not a scrape page, and deliberately not named one — `sheet_import` is 76% of changesets and
// `scrape` 24%, so labelling these figures "scrapes" would misreport three quarters of them.

import { component, useEffect, useState } from "haunted";
import { html, nothing } from "lit-html";
import "./changeset-summaries.css";
import { fetchElections, fetchStateCalendarMonth, fetchStateRollup } from "../../api.js";
import {
  PageLinks,
  SectionNav,
  SectionNavGroup,
  ACTIVITY_SECTION,
  CALENDAR_PATH,
  CURRENT_ITEM,
} from "../../components/section-nav/index.js";
import { stateLabelForCode } from "../../components/ocdid-utils.js";
import { pane } from "../../components/panel/pane.js";
import {
  CHANGESET_OUTCOMES,
  CHANGESET_OUTCOME_LABELS,
} from "../../schemas/changeset-outcome.js";
import { type Election } from "./elections.js";
import { renderMonthGrid } from "./month-grid.js";
import {
  countsByDay,
  isoDay,
  monthLabel,
  railMonths,
  sumCounts,
  totalOf,
  type CalendarDay,
  type DayCounts,
} from "./month-model.js";
import { calendarHref, parseCalendarParams } from "./url-params.js";
import { renderWaitingByState, type StateRollup } from "./waiting-by-state.js";

const WINDOW_DAYS = 30;

const todayUtc = () => isoDay(Date.now());

function renderLegend(totals: DayCounts) {
  return html`<p class="cs-legend">
    ${CHANGESET_OUTCOMES.map(
      (outcome) => html`<span class="cs-outcome cs-outcome--${outcome}"
        >${CHANGESET_OUTCOME_LABELS[outcome]} ${totals[outcome]}</span
      >`,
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
  const [days, setDays] = useState<CalendarDay[] | null>(null);
  const [elections, setElections] = useState<Election[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([fetchStateRollup(WINDOW_DAYS), fetchStateCalendarMonth(params.month)])
      .then(([states, month]: [StateRollup[], CalendarDay[]]) => {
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

  // replaceState: opening a day is not a page to come back to with Back.
  const handlePick = (day: string | null) => {
    setOpenDay(day);
    window.history.replaceState({}, "", calendarHref({ ...params, day }, today));
  };

  const hrefFor = (change: { month?: string; state?: string | null }) =>
    calendarHref({ ...params, day: null, ...change }, today);
  const currentHref = calendarHref({ ...params, day: null }, today);
  const months = railMonths(today, elections.map((entry) => entry.date)).map((month) => ({
    label: monthLabel(month),
    href: hrefFor({ month }),
  }));
  const states = [...(rollup ?? [])]
    .map((row) => row.state)
    .sort((a, b) => stateLabelForCode(a).localeCompare(stateLabelForCode(b)))
    .map((state) => ({ label: stateLabelForCode(state), href: hrefFor({ state }) }));
  const rail = SectionNav(
    "activity",
    SectionNavGroup("months", months, currentHref, CURRENT_ITEM),
    SectionNavGroup(
      "state",
      [{ label: "all states", href: hrefFor({ state: null }) }, ...states],
      currentHref,
      CURRENT_ITEM,
    ),
  );

  const scope = params.state === null ? "all states" : stateLabelForCode(params.state);
  const counts = countsByDay(days ?? [], params.state);
  const totals = sumCounts(counts.values());
  const body = error
    ? html`<p class="cs-note">${error}</p>`
    : rollup === null || days === null
      ? html`<p class="cs-note">Loading…</p>`
      : html`
          ${pane(
            html`<b>${monthLabel(params.month)}</b>
              <span class="pane__title-right">${scope}, ${totalOf(totals)} changesets</span>`,
            null,
            html`${renderLegend(totals)} ${renderRunning(rollup)}
            ${renderMonthGrid({
              month: params.month,
              today,
              state: params.state,
              counts,
              elections,
              openDay,
              onPick: handlePick,
            })}`,
          )}
          ${pane(
            html`<b>waiting by state</b><span class="pane__title-right">oldest first</span>`,
            null,
            renderWaitingByState(
              rollup,
              params.state,
              (state) => hrefFor({ state }),
              WINDOW_DAYS,
            ),
          )}
        `;

  return html`
    <main class="cs-page page-content" data-layout="mux">
      ${PageLinks("activity", ACTIVITY_SECTION, CALENDAR_PATH)}
      <div class="page-head">
        <h1 class="page-head__title">Changesets</h1>
      </div>
      <div class="sectioned">
        <div class="sectioned__rail">${rail}</div>
        <div class="secbody">${body}</div>
      </div>
    </main>
  `;
}

customElements.define(
  "civ-changeset-summaries",
  component(CivChangesetSummaries as any, { useShadowDOM: false }),
);
