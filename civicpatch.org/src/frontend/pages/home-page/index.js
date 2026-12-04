import "./home-page.css";
import "../../components/panel/panel.css";
import { component, useState, useEffect } from "haunted";
import { html } from "lit-html";
import { fetchPeople, fetchDashboard, fetchMapsCoverage } from "../../api.js";
import { useAuth } from "../../hooks/useAuth.js";
import "../../components/badge/badge.js";
import "../../components/leaderboard/index.js";
import "../../components/progress-dashboard/locality-gaps.js";
import "../../components/people-directory/people-directory.ts";
import "../../components/map/browse-map.ts";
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
import { renderHero, renderPublicHome } from "./public-home.ts";
import { renderStateSummary } from "./state-summary.ts";
import { renderStateRegions } from "./state-regions.ts";

// A handful of recognizable towns across different states, each confirmed to already
// have a published roster — a chip that returns nothing undercuts the point of showing one.
const EXAMPLE_LOCATIONS = [
  "Seattle, WA",
  "Austin, TX",
  "Boston, MA",
  "San Francisco, CA",
];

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

  const publicSearch = html`
    <p class="public-home__search-label" aria-hidden="true">search by location</p>
    <civ-jurisdiction-search
      .seedQuery=${exampleQuery}
      .placeholder=${"city, town or county"}
      @jurisdiction-select=${handleSearchSelect}
    ></civ-jurisdiction-search>
    <p class="public-home__try">
      try:
      ${EXAMPLE_LOCATIONS.map(
        (location, index) => html`${index ? ", " : ""}<button
            type="button"
            class="public-home__example"
            @click=${() => setExampleQuery(location)}
          >${location.toLowerCase()}</button>`,
      )}
    </p>
  `;

  const map = html`
    <browse-map
      .state=${selectedState || ""}
      .selectedOcdid=${selectedJurisdictionOcdid || ""}
      .localStatus=${localStatus}
      .coverageSummary=${coverageSummary}
      @on-jurisdiction-change=${handleSelectJurisdictionChange}
      @on-state-change=${handleStateChange}
      @on-county-change=${handleCountyChange}
    ></browse-map>
  `;

  return html`
    <div class="home-page" data-layout="mux">
      ${user
        ? html`
            <div class="sectioned">
              <div class="sectioned__rail home-page__rail">
                <div class="rail-section">
                  ${renderCoverageByState({
                    statesData: dashboardData?.states ?? {},
                    onSelectState: handleCoverageStateSelect,
                    selectedState,
                    isLoggedIn: true,
                  })}
                </div>
                <div class="rail-section">
                  ${renderRecentActivity({
                    entries: recentActivity,
                    canViewProfiles: !!permissions?.can_manage_roles,
                  })}
                </div>
              </div>

              <div class="secbody home-page__main">
                <div class="home-page__map-row">
                  ${map}
                  ${renderBlogUpdates({ updates: blogUpdates })}
                </div>
                ${selectedState
                  ? renderStateSummary({
                      state: selectedState,
                      statesData: dashboardData?.states ?? {},
                      toReview: reviewStats?.available_count ?? 0,
                      hasActiveSession: activeSession != null,
                    })
                  : renderHero(publicSearch)}
                ${selectedState ? "" : renderStateRegions(dashboardData?.states ?? {})}
              </div>
            </div>
          `
        : renderPublicHome({
            search: publicSearch,
            statesData: dashboardData?.states ?? {},
            publications: renderRecentPublications({ publications: recentPublications }),
          })}

      ${user
        ? html`<div class="home-page__below">
            <civ-people-directory
              .local=${people}
              .jurisdictionSelected=${!!selectedJurisdictionOcdid}
            ></civ-people-directory>
          </div>`
        : ""}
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
