import { html, type TemplateResult } from "lit-html";
import "./public-home.css";
import type { DashboardState } from "./coverage-by-state-model.js";
import { renderStateRegions } from "./state-regions.js";

// The links the old footer held, in the row under the states.
function renderAboutLinks() {
  return html`
    <section class="public-home__links" aria-labelledby="public-home-data">
      <h2 id="public-home-data">github</h2>
      <ul>
        <li><a href="https://github.com/civicpatch/open-data">civicpatch/open-data</a></li>
      </ul>
    </section>
    <section class="public-home__links" aria-labelledby="public-home-help">
      <h2 id="public-home-help">help out</h2>
      <ul>
        <li>
          <a href="https://github.com/civicpatch/civicpatch-tools/issues">report issues or suggest features</a>
        </li>
        <li><a href="https://ko-fi.com/civicpatch">support us on ko-fi</a></li>
      </ul>
    </section>
    <section class="public-home__links" aria-labelledby="public-home-about">
      <h2 id="public-home-about">about</h2>
      <ul>
        <li><a href="/blog">blog</a></li>
        <li><a href="/blog/ai-policy">ai policy</a></li>
      </ul>
    </section>
  `;
}

export function renderHero(search: TemplateResult) {
  return html`<div class="public-home__hero">
    <div>
      <h1>who are my representiatives?</h1>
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
    <div class="public-home">
      ${renderHero(search)}
      <div class="public-home__body">
        ${renderStateRegions(statesData)}
        <aside class="public-home__side">${publications} ${renderAboutLinks()}</aside>
      </div>
    </div>
  `;
}
