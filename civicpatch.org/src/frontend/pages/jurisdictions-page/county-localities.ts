import { html } from "lit-html";
import "./county-localities.css";
import "../municipalities-page/county-index.css";
import { renderLocality } from "../municipalities-page/county-index.js";
import type { Locality } from "../municipalities-page/county-index-model.js";

// A county's localities, linked the way the state page links them.
export function renderCountyLocalities(localities: Locality[]) {
  return html`<section class="county-localities" aria-labelledby="county-localities-title">
    <div class="state-regions__head">
      <h2 id="county-localities-title">localities in this county</h2>
      <span class="state-regions__legend">${localities.length}</span>
    </div>
    ${localities.length
      ? html`<div class="county-localities__list">${localities.map(renderLocality)}</div>`
      : html`<p>No localities on record in this county.</p>`}
  </section>`;
}
