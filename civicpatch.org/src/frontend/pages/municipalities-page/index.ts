import { html } from "lit-html";
import { component, useEffect, useState } from "haunted";
import { fetchDashboard, fetchMunicipalityList } from "../../api.js";
import { dateStringToFriendly } from "../../utils/date-utils.js";
import {
  STATUS_FILTER_ALL,
  filterMunicipalities,
  sortMunicipalities,
  computeStatusPillCounts,
  countNeedsReview,
  Municipality,
  SortKey,
  SortDir,
} from "./municipalities-filter.js";
import { renderControls } from "./controls.js";
import { renderMunicipalitiesTable } from "./table.js";
import { paginate } from "./pagination.js";
import { Pagination } from "../../components/pagination/index.js";
import {
  parseMunicipalitiesParams,
  buildMunicipalitiesSearch,
} from "./url-params.js";
import { municipalitiesUrl, countiesUrl } from "./municipalities-routes.js";
import {
  SectionNav,
  SectionNavGroup,
  CURRENT_ITEM,
  type SectionNavItem,
} from "../../components/section-nav/index.js";
import { stateRailItems, type DashboardStates, type PlaceLevel } from "./state-rail.js";
import { stateLabelForCode } from "../../components/ocdid-utils.js";
import "../../components/panel/panel.css";
import { pane } from "../../components/panel/pane.js";
import "./municipalities-page.css";

const COUNTIES_LEVEL = "counties";

interface MunicipalitiesPageProps {
  state?: string;
  level?: string;
}

function MunicipalitiesPage({ state = "", level = "local" }: MunicipalitiesPageProps) {
  const isCounties = level === COUNTIES_LEVEL;
  const sectionLabel: PlaceLevel = isCounties ? "counties" : "municipalities";
  // Municipalities first — it's the bare state URL, the default section a browse
  // link lands on.
  const sections: SectionNavItem[] = [
    { label: "Municipalities", href: municipalitiesUrl(state) },
    { label: "Counties", href: countiesUrl(state) },
  ];
  const currentPath = isCounties ? countiesUrl(state) : municipalitiesUrl(state);

  const [municipalities, setMunicipalities] = useState<Municipality[] | null>(
    null,
  );
  const [states, setStates] = useState<DashboardStates>({});

  const initial = parseMunicipalitiesParams(window.location.search);
  const [query, setQuery] = useState(initial.q);
  const [status, setStatus] = useState<string>(initial.status);
  const [needsReviewOnly, setNeedsReviewOnly] = useState(initial.needsReview);
  const [sortKey, setSortKey] = useState<SortKey>(initial.sortKey);
  const [sortDir, setSortDir] = useState<SortDir>(initial.sortDir);
  const [page, setPage] = useState(initial.page);
  const [perPage, setPerPage] = useState(initial.perPage);

  // One-shot per-state fetch (§8) — search/filter/sort/pagination below all
  // operate on this same in-memory list, no per-interaction network round-trip.
  useEffect(() => {
    if (!state) return;
    fetchMunicipalityList(state, level)
      .then((d) => setMunicipalities(d.data ?? []))
      .catch(() => setMunicipalities([]));
    fetchDashboard()
      .then((d) => setStates(d.data?.states ?? {}))
      .catch(() => {});
  }, [state, level]);

  // Keep the URL in sync with view state (§8.5). replaceState, not pushState —
  // filter/sort/page changes shouldn't spam browser history one entry per click.
  useEffect(() => {
    const search = buildMunicipalitiesSearch({
      q: query,
      status,
      needsReview: needsReviewOnly,
      sortKey,
      sortDir,
      page,
      perPage,
    });
    window.history.replaceState({}, "", `${window.location.pathname}${search}`);
  }, [query, status, needsReviewOnly, sortKey, sortDir, page, perPage]);

  // Any filter/sort change resets to page 1 — staying on e.g. page 5 after a
  // filter narrows the results to 2 pages would show an empty/confusing page.
  const withPageReset = (fn: () => void) => {
    fn();
    setPage(1);
  };

  const handleQueryChange = (value: string) =>
    withPageReset(() => setQuery(value));
  const handleStatusChange = (value: string) =>
    withPageReset(() => setStatus(value));
  const handleNeedsReviewToggle = () =>
    withPageReset(() => setNeedsReviewOnly(!needsReviewOnly));
  const handleSortChange = (key: SortKey) =>
    withPageReset(() => {
      if (key === sortKey) {
        setSortDir(sortDir === "asc" ? "desc" : "asc");
      } else {
        setSortKey(key);
        setSortDir("asc");
      }
    });
  const handlePerPageChange = (value: number) =>
    withPageReset(() => setPerPage(value));
  const handleClearFilters = () =>
    withPageReset(() => {
      setQuery("");
      setStatus(STATUS_FILTER_ALL);
      setNeedsReviewOnly(false);
    });

  const stateLabel = stateLabelForCode(state);
  const all = municipalities ?? [];
  const filtered = filterMunicipalities(all, {
    query,
    status,
    needsReviewOnly,
  });
  const sorted = sortMunicipalities(filtered, { key: sortKey, dir: sortDir });
  const pageInfo = paginate(sorted, page, perPage);
  const cutoff = states[state]?.civicpatch?.cutoff ?? null;
  const railStates = stateRailItems(states, sectionLabel, isCounties ? countiesUrl : municipalitiesUrl);

  // Each pill/toggle's count reflects every filter dimension EXCEPT itself, so it
  // shows what selecting it *would* produce — not the fully-filtered result, which
  // would collapse every inactive pill to zero.
  const statusPillCounts = computeStatusPillCounts(
    filterMunicipalities(all, {
      query,
      status: STATUS_FILTER_ALL,
      needsReviewOnly,
    }),
  );
  const needsReviewCount = countNeedsReview(
    filterMunicipalities(all, { query, status, needsReviewOnly: false }),
  );

  const isUnfiltered =
    !query && status === STATUS_FILTER_ALL && !needsReviewOnly;

  return html`
    <main class="municipalities-page page-content" data-layout="mux">
      <div class="sectioned">
        ${SectionNav(
          sectionLabel,
          sections,
          currentPath,
          SectionNavGroup("states", railStates, currentPath, CURRENT_ITEM),
        )}
        <div class="secbody">
          <div class="page-head">
            <h1 class="page-head__title">${stateLabel} ${sectionLabel}</h1>
          </div>
          ${municipalities === null
            ? html`<p>Loading…</p>`
            : html`
                ${pane(
                  html`<b>${sectionLabel}</b>
                    <span class="pane__title-right">
                      ${isUnfiltered
                        ? `${sorted.length}`
                        : `${sorted.length} of ${all.length}`}
                    </span>`,
                  null,
                  html`${renderControls({
                    query,
                    onQueryChange: handleQueryChange,
                    status,
                    onStatusChange: handleStatusChange,
                    statusPillCounts,
                    needsReviewOnly,
                    onNeedsReviewToggle: handleNeedsReviewToggle,
                    needsReviewCount,
                    sectionLabel,
                  })}
                  ${cutoff
                    ? html`<p class="municipalities-page__cutoff">
                        Up to date = scraped after ${dateStringToFriendly(cutoff)}.
                      </p>`
                    : ""}
                  ${renderMunicipalitiesTable({
                    municipalities: pageInfo.pageItems,
                    sectionLabel,
                    onClearFilters: handleClearFilters,
                    sortKey,
                    sortDir,
                    onSortChange: handleSortChange,
                  })}
                  ${pageInfo.total > 0
                    ? html`<p class="municipalities-page__range">
                          ${pageInfo.start}–${pageInfo.end} of ${pageInfo.total}
                        </p>
                        ${Pagination({
                          page,
                          totalPages: pageInfo.totalPages,
                          onPrevious: () => setPage(page - 1),
                          onNext: () => setPage(page + 1),
                          perPage,
                          onPerPageChange: handlePerPageChange,
                        })}`
                    : ""}`,
                )}
              `}
        </div>
      </div>
    </main>
  `;
}

customElements.define(
  "municipalities-page",
  component(MunicipalitiesPage as any, {
    useShadowDOM: false,
    observedAttributes: ["state", "level"],
  }),
);
