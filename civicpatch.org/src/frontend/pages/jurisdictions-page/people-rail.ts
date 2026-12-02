import { html, nothing } from "lit-html";
import { groupCardsByRole } from "../../components/people/person-card-grid.js";
import { personOf } from "../../components/people/person-cards.js";
import type { RoleOption } from "../../components/posts-list/posts-model.js";
import type { OrganizationGroup } from "./roster-organization-grouping.js";

// The rail's second pane: who is on the roster, by organization, in the roster's own order.
export function PeopleRail(groups: OrganizationGroup[], roles: RoleOption[]) {
  const peopled = groups.filter((group) => group.cards.length);
  if (!peopled.length) return nothing;
  return html`<section class="rail-people" aria-label="people">
    <div class="secnav__group">people</div>
    ${peopled.map(
      (group) => html`<div class="rail-people__organization">
          <span class="secnav__label">${group.organization.name}</span>
          <span class="rail-filters__count">${group.cards.length}</span>
        </div>
        <ul class="rail-people__list">
          ${groupCardsByRole(group.cards, roles).flatMap((roleGroup) =>
            roleGroup.people.map(
              ({ card }) => html`<li class="rail-people__person">${personOf(card)?.name ?? ""}</li>`,
            ),
          )}
        </ul>`,
    )}
  </section>`;
}
