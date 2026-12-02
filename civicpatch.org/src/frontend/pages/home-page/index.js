import "./home-page.css";
import "../../components/panel/panel.css";
import { component, useState, useEffect } from "haunted";
import { html } from "lit-html";
import { fetchPeople, fetchDashboard, fetchMapsCoverage } from "../../api.js";
import { useAuth } from "../../hooks/useAuth.js";
import "../../components/badge/badge.js";
import "../../components/leaderboard/index.js";
import "../../components/select-state/select-state.js";
import "../../components/progress-dashboard/locality-gaps.js";
import "../../components/people-directory/people-directory.ts";
import "../../components/map/browse-map.ts";
import { renderFreshnessWidget } from "../../components/progress-dashboard/freshness-widget.ts";
import "../../components/jurisdiction-search/jurisdiction-search.ts";
import { jurisdictionOcdidToPath } from "../../components/ocdid-utils.js";
import { useStateCoverage } from "./use-state-coverage.ts";
import { useReviewProgress } from "./use-review-progress.ts";
import { useRecentPublications } from "./use-recent-publications.ts";
import { renderRecentPublications } from "./recent-publications.ts";
import { useRecentActivity } from "./use-recent-activity.ts";
import { renderRecentActivity } from "./recent-activity.ts";
import { renderCoverageByState } from "./coverage-by-state.ts";
import { useBlogUpdates } from "./use-blog-updates.ts";
import { renderBlogUpdates } from "./blog-updates.ts";
import { municipalitiesUrl } from "../municipalities-page/municipalities-routes.ts";
import { pane } from "../../components/panel/pane.ts";
import "../../components/verify-cta/verify-cta.ts";
import { stateLabelForCode } from "../../components/ocdid-utils.js";

// A handful of recognizable towns across different states, each confirmed to already
// have a published roster — a chip that returns nothing undercuts the point of showing one.
const EXAMPLE_LOCATIONS = [
  "Seattle, WA",
  "Austin, TX",
  "Boston, MA",
  "San Francisco, CA",
];

// The demo's "start reviewing": how much waits in the picked state, then the session lengths and the button.
function renderStartReviewing(toReview, state, hasActiveSession) {
  const note = !state
    ? "Pick a state on the map or in the coverage list."
    : toReview
      ? `${toReview} ${toReview === 1 ? "card" : "cards"} waiting in ${stateLabelForCode(state)}.`
      : `Nothing waiting in ${stateLabelForCode(state)}.`;
  return pane(
    html`<b>start reviewing</b>`,
    null,
    html`<p class="home-page__review-note">${note}</p>
      <civ-verify-cta
        .toReviewCount=${toReview}
        .state=${state}
        .hasActiveSession=${hasActiveSession}
      ></civ-verify-cta>`,
    undefined,
    undefined,
    "home-page__review",
  );
}

function HomePage() {
  const { user, permissions } = useAuth();
  const [selectedState, setSelectedState] = useState("");
  const [selectedJurisdictionOcdid, setSelectedJurisdictionOcdid] =
    useState(null);
  const [selectedCountyOcdid, setSelectedCountyOcdid] = useState(null);
  const [exampleQuery, setExampleQuery] = useState("");
  const [people, setPeople] = useState([]);
  const [dashboardData, setDashboardData] = useState(null);
  const [coverageSummary, setCoverageSummary] = useState({});
  const { localStatus } = useStateCoverage(selectedState);
  const { reviewStats, activeSession } = useReviewProgress(user, selectedState);
  const { recentPublications } = useRecentPublications();
  const { entries: recentActivity } = useRecentActivity(!!user);
  const { blogUpdates } = useBlogUpdates();

  useEffect(() => {
    if (!selectedJurisdictionOcdid) {
      setPeople([]);
      return;
    }
    fetchPeople(selectedJurisdictionOcdid).then((data) => setPeople(data.data));
  }, [selectedJurisdictionOcdid]);

  useEffect(() => {
    fetchDashboard().then((data) => setDashboardData(data.data));
  }, []);

  useEffect(() => {
    fetchMapsCoverage()
      .then((data) => setCoverageSummary(data.data ?? {}))
      .catch(() => {});
  }, []);

  useEffect(() => {
    const handler = (e) =>
      setSelectedState((e.detail.state || "").toLowerCase());
    document.addEventListener("state-select", handler);
    return () => document.removeEventListener("state-select", handler);
  }, []);

  const handleStateChange = (event) => {
    setSelectedState((event.detail.state || "").toLowerCase());
    setSelectedCountyOcdid(null);
    setSelectedJurisdictionOcdid(null);
  };

  const handleCoverageStateSelect = (stateCode) =>
    handleStateChange({ detail: { state: stateCode } });

  const handleCountyChange = (event) => {
    setSelectedCountyOcdid(event.detail.jurisdiction_ocdid);
    setSelectedJurisdictionOcdid(null);
  };

  // Map clicks stay exploratory — they fill the directory preview below rather than
  // leaving the page, since browsing the map is a different intent than search.
  const handleSelectJurisdictionChange = (event) => {
    setSelectedJurisdictionOcdid(event.detail.jurisdiction_ocdid);
  };

  // A search hit is a deliberate pick, not a browse — it navigates straight to the
  // jurisdiction's own page rather than previewing it in place.
  const handleSearchSelect = (event) => {
    window.location.href = `/${jurisdictionOcdidToPath(event.detail.jurisdiction_ocdid)}`;
  };

  // Shared between both layouts below: boxed in a panel for the logged-in grid,
  // unboxed in the logged-out hero — the search itself doesn't change.
  const finder = html`
    <div class="home-page__finder-search">
      <div class="home-page__example-chips">
        ${EXAMPLE_LOCATIONS.map(
          (location) => html`
            <button
              type="button"
              class="home-page__example"
              @click=${() => setExampleQuery(location)}
            >
              ${location}
            </button>
          `,
        )}
      </div>

      <civ-jurisdiction-search
        .seedQuery=${exampleQuery}
        @jurisdiction-select=${handleSearchSelect}
      ></civ-jurisdiction-search>
    </div>

    <div class="home-page__finder-divider"><span>or</span></div>

    <div class="home-page__finder-browse">
      <civ-select-state
        .selected=${selectedState}
        @state-change=${handleStateChange}
      ></civ-select-state>

      ${selectedState && dashboardData?.states?.[selectedState]
        ? html`
            <a
              class="home-page__browse-link"
              role="button"
              href="${municipalitiesUrl(selectedState)}"
            >
              Browse <i class="fa-solid fa-arrow-right"></i>
            </a>
          `
        : html`
            <span
              class="home-page__browse-link home-page__browse-link--disabled"
              aria-disabled="true"
            >
              Browse <i class="fa-solid fa-arrow-right"></i>
            </span>
          `}
    </div>
  `;

  return html`
    <div class="home-page" data-layout=${user ? "mux" : ""}>
      ${user
        ? html`
            <div class="home-page__grid home-page__grid--3col">
              <div class="home-page__select-col">
                ${pane(
                  html`<b>search</b>`,
                  null,
                  html`${finder}`,
                  undefined,
                  undefined,
                  "home-page__finder",
                )}

                ${renderCoverageByState({
                  statesData: dashboardData?.states ?? {},
                  onSelectState: handleCoverageStateSelect,
                  selectedState,
                  isLoggedIn: true,
                })}
              </div>

              <div class="home-page__second-col">
                <browse-map
                  .state=${selectedState || ""}
                  .selectedOcdid=${selectedJurisdictionOcdid || ""}
                  .localStatus=${localStatus}
                  .coverageSummary=${coverageSummary}
                  @on-jurisdiction-change=${handleSelectJurisdictionChange}
                  @on-state-change=${handleStateChange}
                  @on-county-change=${handleCountyChange}
                ></browse-map>
                ${renderStartReviewing(
                  reviewStats?.available_count ?? 0,
                  selectedState,
                  activeSession != null,
                )}
                ${selectedState
                  ? renderFreshnessWidget({
                      stats: dashboardData,
                      state: selectedState,
                    })
                  : ""}
                ${renderBlogUpdates({ updates: blogUpdates })}
              </div>

              <div class="home-page__third-col">
                ${renderRecentActivity({
                  entries: recentActivity,
                  canViewProfiles: !!permissions?.can_manage_roles,
                })}
              </div>
            </div>
          `
        : html`
            <div class="home-hero">${finder}</div>

            <div class="home-page__grid">
              <div class="home-page__select-col">
                ${renderCoverageByState({
                  statesData: dashboardData?.states ?? {},
                  onSelectState: handleCoverageStateSelect,
                  selectedState,
                  isLoggedIn: false,
                })}
              </div>

              <div class="home-page__second-col">
                ${renderRecentPublications({
                  publications: recentPublications,
                })}
              </div>
            </div>
          `}

      <div class="home-page__below">
        <civ-people-directory
          .local=${people}
          .jurisdictionSelected=${!!selectedJurisdictionOcdid}
        ></civ-people-directory>
      </div>
    </div>
  `;
}

customElements.define(
  "home-page",
  component(HomePage, {
    useShadowDOM: false,
    observedAttributes: [],
  }),
);
