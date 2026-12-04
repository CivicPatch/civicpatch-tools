import { html } from "lit-html";
import { component, useEffect, useState } from "haunted";
import { fetchRosterComparisons } from "../../api-roster-comparisons.js";
import { Pagination } from "../../components/pagination/index.js";
import { PageLinks, SectionNav, manageSection } from "../../components/section-nav/index.js";
import { useAuth } from "../../hooks/useAuth.js";
import { formatDateTime } from "../../utils/date-utils.js";
import { pane } from "../../components/panel/pane.js";
import { openRowLink } from "../../utils/row-link.js";
import { authorDisplayMode } from "../home-page/recent-activity.js";
import { outcomeBar } from "../roster-comparison-page/summary.js";
import { type RosterComparisonListItem, type RosterComparisonListPage } from "../roster-comparison-page/types.js";
import { matchedShare, runsRailGroup } from "./runs-rail.js";
import "../../components/panel/panel.css";
import "../roster-comparison-page/roster-comparison-page.css";

const PER_PAGE = 20;
const PAGE_PATH = "/roster-comparisons";

function runRow(run: RosterComparisonListItem, canViewProfiles: boolean) {
  const outcomes = run.rates.outcomes;
  return html`<tr class="row-link" @click=${openRowLink}>
    <td>${run.state.toUpperCase()}</td>
    <td><a href=${run.page_url} data-row-link>${formatDateTime(run.started_at)}</a></td>
    <td>${authorDisplayMode(false, canViewProfiles) === "link"
      ? html`<a href=${`/~${run.started_by}`}>${run.started_by}</a>`
      : run.started_by}</td>
    <td class="rc-number">${run.jurisdictions_named}</td>
    <td>${outcomeBar(outcomes, run.state.toUpperCase(), true)}</td>
    <td class="rc-number">${matchedShare(run)}</td>
    <td><a href=${run.page_url}>open</a></td>
  </tr>`;
}

function runsTable(
  page: RosterComparisonListPage,
  onPage: (page: number) => void,
  canViewProfiles: boolean,
) {
  if (!page.data.length) {
    return html`<p class="rc-note">No comparisons yet. An agent starts one by uploading a roster; see "Connect your agent" on Settings, API keys.</p>`;
  }
  return html`<div class="rc-scroll">
      <table class="rc-table rc-table--runs">
        <thead>
          <tr>
            <th>State</th>
            <th>Run</th>
            <th>By</th>
            <th class="rc-number">Jurisdictions</th>
            <th>People</th>
            <th class="rc-number">Matched</th>
            <th><span class="visually-hidden">Open</span></th>
          </tr>
        </thead>
        <tbody>${page.data.map((run) => runRow(run, canViewProfiles))}</tbody>
      </table>
    </div>
    ${Pagination({
      page: page.page,
      totalPages: page.total_pages,
      onPrevious: () => onPage(page.page - 1),
      onNext: () => onPage(page.page + 1),
    })}`;
}

function RosterComparisonsPage() {
  const { permissions } = useAuth();
  const [page, setPage] = useState<RosterComparisonListPage | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = (pageNumber: number) =>
    fetchRosterComparisons(pageNumber, PER_PAGE).then(setPage, (e) => setError(String(e)));

  useEffect(() => {
    load(1);
  }, []);

  return html`<main class="page-content rc-page" data-layout="mux">
    ${PageLinks("manage", manageSection(permissions), PAGE_PATH)}
    <div class="sectioned">
      ${page?.data.length
        ? html`<div class="sectioned__rail">${SectionNav("manage", runsRailGroup(page.data, ""))}</div>`
        : ""}
      <div class="secbody">
        <div class="page-head">
          <h1 class="page-head__title">Roster comparisons</h1>
          <span class="page-head__desc">a roster from outside, compared with ours</span>
        </div>
        ${pane(
          html`<b>runs</b><span class="pane__title-right rc-sort-note">newest first</span>`,
          null,
          html`${error ? html`<p class="rc-error">${error}</p>` : null}
          ${page
            ? runsTable(page, load, !!permissions?.can_manage_roles)
            : html`<p class="rc-note">Loading…</p>`}`,
        )}
      </div>
    </div>
  </main>`;
}

customElements.define("roster-comparisons-page", component(RosterComparisonsPage as any, { useShadowDOM: false }));
