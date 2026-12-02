import { html } from "lit-html";
import "./county-index.css";
import { jurisdictionOcdidToPath } from "../../components/ocdid-utils.js";
import type { CountyGroup, Locality } from "./county-index-model.js";

const NO_COUNTY = "no county";

const recordHref = (ocdid: string) => `/${jurisdictionOcdidToPath(ocdid)}`;

export function renderLocality(locality: Locality) {
  return html`<a
    class="county-index__locality county-index__locality--${locality.status}"
    href=${recordHref(locality.jurisdiction_ocdid)}
    >${locality.name}</a
  >`;
}

function renderGroup({ county, localities }: CountyGroup) {
  return html`<section class="county-index__group">
    <h3 class="county-index__county">
      ${county ? html`<a href=${recordHref(county.jurisdiction_ocdid)}>${county.name}</a>` : NO_COUNTY}
      <span>${localities.length}</span>
    </h3>
    ${localities.map(renderLocality)}
  </section>`;
}

// Up to date and stale are the only coloured statuses; the rest read as plain text.
export function renderLegend() {
  return html`key: <span class="county-index__key-fresh">up to date</span>,
    <span class="county-index__key-stale">stale</span>, plain: no data yet`;
}

export function renderCountyIndex(groups: CountyGroup[]) {
  return html`<div class="county-index">${groups.map(renderGroup)}</div>`;
}
