import { html, type TemplateResult } from "lit-html";
import "./public-home.css";
import type { DashboardState } from "../../components/progress-dashboard/dashboard-state.js";
import { renderStateRegions } from "./state-regions.js";

// Who we are and where the data lives, below the page.
function renderFooter() {
  return html`
    <footer class="public-home__footer">
      <section aria-labelledby="public-home-data">
        <h2 id="public-home-data">github</h2>
        <a href="https://github.com/civicpatch/open-data">civicpatch/open-data</a>
      </section>
      <section aria-labelledby="public-home-help">
        <h2 id="public-home-help">help out</h2>
        <a href="https://github.com/civicpatch/civicpatch-tools/issues">report issues or suggest features</a>
        <a href="https://ko-fi.com/civicpatch">support us on ko-fi</a>
      </section>
      <section aria-labelledby="public-home-about">
        <h2 id="public-home-about">about</h2>
        <a href="/blog">blog</a>
        <a href="/blog/ai-policy">ai policy</a>
      </section>
    </footer>
  `;
}

export function renderHero(search: TemplateResult) {
  return html`<div class="public-home__hero">
    <div>
      <h1>who are my representatives?</h1>
      <p>contact information for local and county officials in the united states</p>
    </div>
    <div class="public-home__search">${search}</div>
  </div>`;
}

export function renderPublicHome({
  search,
  statesData,
  publications,
}: {
  search: TemplateResult;
  statesData: Record<string, DashboardState>;
  publications: TemplateResult;
}) {
  return html`
    <div class="home-page__main">${renderHero(search)} ${renderStateRegions(statesData)} ${publications}</div>
    ${renderFooter()}
  `;
}
