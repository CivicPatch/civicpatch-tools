// The person page: a header in the roster card's layout, the timeline, one section per organization.
// Pure renders; the page loads the data.

import { html, nothing } from "lit-html";
import "../../components/person-image.js";
import "../../components/people/person-card-grid.css";
import "./person-page.css";
import { renderFields } from "../../components/people/person-card-grid.js";
import { renderSources, sourceMapFor, type SourceMap } from "../../components/review-preview/preview-values.js";
import type { Person } from "../../components/edit-people/person-edit-utils.js";
import { jurisdictionOcdidToPath, jurisdictionOcdidToState, stateLabelForCode } from "../../components/ocdid-utils.js";
import { municipalitiesUrl } from "../municipalities-page/municipalities-routes.js";
import { countOf } from "../jurisdictions-page/jurisdiction-lede.js";
import type { MembershipPeriod } from "../../schemas/membership-period.js";
import { formatDay } from "../../utils/day-format.js";
import {
  buildTimeline,
  byOrganization,
  roleAndLabel,
  onWebsiteFrom,
  termText,
  type OrganizationMemberships,
  type Timeline,
} from "./person-timeline-model.js";

const AVATAR_SIZE = "var(--row-photo)";

export interface PersonPageData {
  person: Person;
  memberships: MembershipPeriod[];
  jurisdiction_name: string;
  first_check: string | null;
}

function renderBreadcrumb(person: Person, jurisdictionName: string) {
  const state = jurisdictionOcdidToState(person.jurisdiction_ocdid);
  return html`<nav class="breadcrumb" aria-label="Breadcrumb">
    <a href=${municipalitiesUrl(state)}>${stateLabelForCode(state)}</a>
    <span aria-hidden="true">/</span>
    <a href=${`/${jurisdictionOcdidToPath(person.jurisdiction_ocdid)}`}>${jurisdictionName}</a>
    <span aria-hidden="true">/</span>
    <span aria-current="page">${person.name}</span>
  </nav>`;
}

// The ongoing membership names the person; with none, the most recent one does.
function headlineMembership(memberships: MembershipPeriod[]): MembershipPeriod | null {
  return memberships.find((period) => period.closed_on === null) ?? memberships[0] ?? null;
}

function renderHeader(data: PersonPageData, sources: SourceMap) {
  const { person, memberships, jurisdiction_name } = data;
  const headline = headlineMembership(memberships);
  const subtitle = [headline ? roleAndLabel(headline) : "", jurisdiction_name].filter(Boolean).join(", ");
  const idRow = html`<span class="pv">
    <span class="pvk">id</span>
    <span class="pvv person-page__id">${person.id}</span>
  </span>`;
  return html`<div class="rperson person-page__header">
    <span class="pc-av"><person-image .person=${person} .size=${AVATAR_SIZE}></person-image></span>
    <span class="pc-ident">
      <span class="pc-open">
        <h1 class="pc-name person-page__name">${person.name}</h1>
        ${subtitle ? html`<span class="pc-sub">${subtitle}</span>` : nothing}
      </span>
      ${renderFields(person, sources, idRow)}
    </span>
  </div>`;
}

function renderLegend(jurisdictionName: string) {
  return html`<div class="person-timeline__legend">
    <span class="person-timeline__key"
      ><span class="person-timeline__seen-key" aria-hidden="true"></span>on the ${jurisdictionName} website</span
    >
    <span class="person-timeline__key"
      ><span class="person-timeline__term" aria-hidden="true"><span></span></span>term of office</span
    >
  </div>`;
}

function renderTimelineTrack(timeline: Timeline) {
  return html`<div role="img" aria-label=${timeline.aria_label}>
    ${timeline.rows.map(
      (row) => html`<div class="person-timeline__row">
        <div class="person-timeline__post">
          ${row.period.post_label}
          <div class="person-page__muted">${row.period.organization_name}</div>
        </div>
        <div class="person-timeline__track">
          ${timeline.years.map((year) => html`<span class="person-timeline__grid" style="left: ${year.left}"></span>`)}
          <span class="person-timeline__seen" style="left: ${row.seen.left}; width: ${row.seen.width}"></span>
          ${row.term
            ? html`<span class="person-timeline__term person-timeline__term--placed" style="left: ${row.term.left}; width: ${row.term.width}"
                ><span></span
              ></span>`
            : nothing}
        </div>
      </div>`,
    )}
    <div class="person-timeline__row person-timeline__row--axis">
      <div class="person-timeline__post"></div>
      <div class="person-timeline__track person-timeline__axis">
        ${timeline.years.map((year) => html`<span class="person-timeline__year" style="left: ${year.left}">${year.label}</span>`)}
      </div>
    </div>
  </div>`;
}

function renderTimeline(data: PersonPageData, today: string, sections: OrganizationMemberships[]) {
  return html`<section class="person-page__section">
    <div class="person-page__section-head">
      <h2 class="person-page__section-title">timeline</h2>
      <span class="person-page__muted"
        >${countOf(data.memberships.length, "membership", "memberships")},
        ${countOf(sections.length, "organization", "organizations")}</span
      >
    </div>
    ${renderLegend(data.jurisdiction_name)} ${renderTimelineTrack(buildTimeline(data.memberships, today))}
  </section>`;
}

function renderMembership(period: MembershipPeriod, firstCheck: string | null, sources: SourceMap) {
  return html`<div class="person-membership">
    <div class="person-page__muted">${period.post_label}</div>
    <div class="person-membership__body">
      <div class="person-membership__values">
        <span class="pvk">role</span><span class="person-membership__role">${roleAndLabel(period)}</span>
        <span class="pvk">on website from</span><span>${onWebsiteFrom(period, firstCheck)}</span>
        ${period.closed_on === null
          ? nothing
          : html`<span class="pvk">on website until</span><span>${formatDay(period.closed_on)}</span>`}
        <span class="pvk">term of office</span><span>${termText(period)}</span>
      </div>
      <span class="pc-srcs">${renderSources({ source_urls: period.source_urls }, sources)}</span>
    </div>
  </div>`;
}

function renderOrganization(section: OrganizationMemberships, firstCheck: string | null, sources: SourceMap) {
  return html`<section class="person-page__section">
    <div class="person-page__section-head person-page__section-head--ruled">
      <h2 class="person-page__section-title">${section.organization_name}</h2>
      <span class="person-page__muted">${countOf(section.memberships.length, "membership", "memberships")}</span>
    </div>
    ${section.memberships.map((period) => renderMembership(period, firstCheck, sources))}
  </section>`;
}

export function renderPersonPage(data: PersonPageData, today: string) {
  const sources = sourceMapFor([data.person, ...data.memberships.map((period) => ({ source_urls: period.source_urls }))]);
  const sections = byOrganization(data.memberships);
  return html`<div class="person-page">
    ${renderBreadcrumb(data.person, data.jurisdiction_name)} ${renderHeader(data, sources)}
    ${data.memberships.length
      ? html`${renderTimeline(data, today, sections)}
        ${sections.map((section) => renderOrganization(section, data.first_check, sources))}`
      : nothing}
  </div>`;
}
