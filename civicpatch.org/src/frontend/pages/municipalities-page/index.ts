import { html } from "lit-html";
import { component, useEffect, useState } from "haunted";
import { fetchDashboard, fetchMunicipalityList } from "../../api.js";
import { useAuth } from "../../hooks/useAuth.js";
import { municipalitiesUrl } from "./municipalities-routes.js";
import {
  SectionNav,
  SectionNavGroup,
  CURRENT_ITEM,
} from "../../components/section-nav/index.js";
import { stateRailItems, type DashboardStates } from "./state-rail.js";
import { stateLabelForCode } from "../../components/ocdid-utils.js";
import { filterGroups, groupByCounty, type CountyGroup, type Locality } from "./county-index-model.js";
import { renderCountyIndex, renderLegend } from "./county-index.js";
// The home page's own stylesheets, so this page keeps its look without a second copy.
import "../home-page/public-home.css";
import "../home-page/state-regions.css";
import "./state-page.css";

const LOCAL_LEVEL = "local";

interface MunicipalitiesPageProps {
  state?: string;
}

interface StateBody {
  stateName: string;
  localities: Locality[] | null;
  groups: CountyGroup[];
  query: string;
  onQuery: (query: string) => void;
}

const countyCount = (groups: CountyGroup[]) => groups.filter((group) => group.county).length;

function renderIndex(localities: Locality[] | null, groups: CountyGroup[]) {
  if (localities === null) return html`<p>Loading…</p>`;
  return html`<section class="state-regions" aria-labelledby="state-page-counties">
    <div class="state-regions__head">
      <h2 id="state-page-counties">by county</h2>
      <span class="state-regions__legend">${renderLegend()}</span>
    </div>
    ${groups.length ? renderCountyIndex(groups) : html`<p>No localities match.</p>`}
  </section>`;
}

function renderStateBody({ stateName, localities, groups, query, onQuery }: StateBody) {
  return html`<div class="public-home">
    <div class="public-home__hero">
      <div>
        <h1>${stateName}</h1>
        ${localities
          ? html`<p>${localities.length} localities in ${countyCount(groupByCounty(localities))} counties.</p>`
          : null}
      </div>
      <div class="public-home__search">
        <p class="public-home__search-label">search ${stateName}</p>
        <input
          type="search"
          placeholder="city, town or county"
          aria-label="search localities or counties"
          .value=${query}
          @input=${(e: Event) => onQuery((e.target as HTMLInputElement).value)}
        />
      </div>
    </div>
    <div class="state-page__body">${renderIndex(localities, groups)}</div>
  </div>`;
}

function MunicipalitiesPage({ state = "" }: MunicipalitiesPageProps) {
  const { loading } = useAuth();
  const [localities, setLocalities] = useState<Locality[] | null>(null);
  const [states, setStates] = useState<DashboardStates>({});
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!state) return;
    fetchMunicipalityList(state, LOCAL_LEVEL)
      .then((d) => setLocalities(d.data ?? []))
      .catch(() => setLocalities([]));
    fetchDashboard()
      .then((d) => setStates(d.data?.states ?? {}))
      .catch(() => {});
  }, [state]);

  if (loading) return null;

  const currentPath = municipalitiesUrl(state);
  const railStates = stateRailItems(states, "municipalities", municipalitiesUrl);
  const body = {
    stateName: stateLabelForCode(state).toLowerCase(),
    localities,
    groups: filterGroups(groupByCounty(localities ?? []), query),
    query,
    onQuery: setQuery,
  };

  // Signed out or in, the same page: the other states are the sidebar.
  return html`
    <main class="municipalities-page page-content" data-layout="mux">
      <div class="sectioned">
        <div class="sectioned__rail">
          ${SectionNav("localities", SectionNavGroup("states", railStates, currentPath, CURRENT_ITEM))}
        </div>
        <div class="secbody">${renderStateBody(body)}</div>
      </div>
    </main>
  `;
}

customElements.define(
  "municipalities-page",
  component(MunicipalitiesPage as any, {
    useShadowDOM: false,
    observedAttributes: ["state"],
  }),
);
