import { html, nothing, type TemplateResult } from "lit-html";
import "./visitor-place.css";
import "../../components/person-image.js";
import { groupCardsByRole } from "../../components/people/person-card-grid.js";
import { personOf, type PersonCard } from "../../components/people/person-cards.js";
import type { RoleOption } from "../../components/posts-list/posts-model.js";
import { jurisdictionOcdidToState, stateLabelForCode } from "../../components/ocdid-utils.js";
import { municipalitiesUrl } from "../municipalities-page/municipalities-routes.js";
import { loginUrl } from "../../components/email-login/after-login-path.js";
import type { OrganizationGroup } from "./roster-organization-grouping.js";
import { visitorRoleLabel } from "./visitor-place-model.js";

interface VisitorPlaceProps {
  ocdid: string;
  name: string;
  lede: TemplateResult | string | typeof nothing;
  groups: OrganizationGroup[];
  roles: RoleOption[];
  website: string | null;
  population: number | null;
  governmentForm: string | null;
  activityHref: string;
  countyLocalities: TemplateResult | typeof nothing;
}

const hostOf = (url: string) => (URL.canParse(url) ? new URL(url).host.replace(/^www\./, "") : url);

function renderPerson(card: PersonCard, roleId: string | null, groupLabel: string) {
  const person = personOf(card);
  if (!person) return nothing;
  const roleLabel = visitorRoleLabel(roleId, groupLabel, (person.memberships ?? []).map((m) => m.label));
  return html`<li class="visitor-place__person">
    <person-image .person=${person} .size=${"3rem"}></person-image>
    <div>
      <b>${person.name}</b>
      <span class="visitor-place__role">${roleLabel.toLowerCase()}</span>
    </div>
    <div class="visitor-place__contact">
      ${person.phones.map((phone) => html`<div>${phone}</div>`)}
      ${person.emails.map((email) => html`<div><a href="mailto:${email}">${email}</a></div>`)}
    </div>
  </li>`;
}

function renderOrganization(group: OrganizationGroup, roles: RoleOption[]) {
  return html`<section class="visitor-place__organization" aria-label=${group.organization.name}>
    <div class="state-regions__head">
      <h2>${group.organization.name.toLowerCase()}</h2>
      <span class="state-regions__legend">${group.cards.length} people</span>
    </div>
    <ul class="visitor-place__people">
      ${groupCardsByRole(group.cards, roles).flatMap((roleGroup) =>
        roleGroup.people.map(({ card }) => renderPerson(card, roleGroup.roleId, roleGroup.roleLabel)),
      )}
    </ul>
  </section>`;
}

function renderAbout({ website, population, governmentForm }: VisitorPlaceProps) {
  return html`<section class="public-home__links" aria-labelledby="visitor-place-about">
    <h2 id="visitor-place-about">about</h2>
    <ul>
      ${website ? html`<li>website: <a href=${website}>${hostOf(website)}</a></li>` : nothing}
      ${population ? html`<li>population: ${population.toLocaleString("en-US")}</li>` : nothing}
      ${governmentForm ? html`<li>government form: ${governmentForm.toLowerCase()}</li>` : nothing}
    </ul>
  </section>`;
}

// Signed out, a place reads like the home page: who holds office and how to reach them, nothing to edit.
export function renderVisitorPlace(props: VisitorPlaceProps) {
  const { ocdid, name, lede, groups, roles, activityHref, countyLocalities } = props;
  const state = jurisdictionOcdidToState(ocdid);
  const peopled = groups.filter((group) => group.cards.length);
  return html`<div class="public-home">
    <div class="public-home__hero">
      <div>
        <p class="visitor-place__crumb">
          <a href=${municipalitiesUrl(state)}>${stateLabelForCode(state).toLowerCase()}</a> / ${name.toLowerCase()}
        </p>
        <h1>${name.toLowerCase()}</h1>
        <p>${lede}</p>
      </div>
      <div></div>
    </div>
    <div class="visitor-place__body">
      <div>${peopled.map((group) => renderOrganization(group, roles))} ${countyLocalities}</div>
      <aside class="visitor-place__side">
        ${renderAbout(props)}
        <section class="public-home__links" aria-labelledby="visitor-place-record">
          <h2 id="visitor-place-record">this record</h2>
          <ul>
            <li><a href=${activityHref}>what changed</a></li>
            <li><a href=${loginUrl(`/${ocdid}`)}>report a problem</a> (sign in)</li>
          </ul>
        </section>
      </aside>
    </div>
  </div>`;
}
