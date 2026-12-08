// One organization's people in the roster pane, drawn with the same grouped card grid either way —
// the .rgroup/.rperson pattern (bucket-1 option 1b of the officials-card audit). `onOpenPerson` is
// what makes a card open into the inline editor; withholding it is how the open-PR guard and the
// read-only case are expressed, not a second kind of card.

import { html, nothing } from "lit-html";
import "../../components/person-image.js";
import {
  renderPersonCardGrid,
} from "../../components/people/person-card-grid.js";
import { renderInlinePersonEditor } from "../../components/person-editor/inline-editor.js";
import { type PersonEditorProps } from "../../components/person-editor/person-editor.js";
import { type PersonCard } from "../../components/people/person-cards.js";
import { type RoleOption } from "../../components/posts-list/posts-model.js";
import { SOURCE_LINK_TARGET } from "../../utils/source-links.js";
import { countOf } from "./jurisdiction-lede.js";
import { heldPostCount, type OrganizationGroup } from "./roster-organization-grouping.js";
import { personUrl } from "../person-page/person-routes.js";
import { renderEmptyPost } from "./roster-as-of.js";
import type { EmptyPost } from "./roster-history-model.js";

const ROSTER_PERSON_ID_PREFIX = "roster-person-";

export interface RosterCardsProps {
  group: OrganizationGroup;
  actions?: unknown;
  onOpenPerson: ((card: PersonCard, fieldKey: string | null) => void) | null;
  openCardKey: string | null;
  editorFor: ((card: PersonCard) => PersonEditorProps) | null;
  // Global role vocabulary, in canonical priority order — the card grid uses it to group
  // people under their best-ranked role.
  roles: RoleOption[];
  personHref: ((card: PersonCard) => string) | null;
  emptyPosts: EmptyPost[];
}

export function renderRosterCards(props: RosterCardsProps) {
  const { group, actions, onOpenPerson, openCardKey, editorFor, roles, personHref, emptyPosts } = props;
  const { organization, cards } = group;

  return html`<section class="org-roster">
    <div class="org-roster__head">
      <h2 class="org-roster__name">${organization.name}</h2>
      <span class="jurisdiction-section__meta"
        >${countOf(heldPostCount(group), "post", "posts")}, ${countOf(cards.length, "person", "people")}</span
      >
      ${organization.url
        ? html`<a class="org-roster__url" href=${organization.url} target=${SOURCE_LINK_TARGET}
            >${organization.url}</a
          >`
        : nothing}
      ${actions ? html`<span class="jurisdiction-section__actions">${actions}</span>` : nothing}
    </div>
    ${cards.length
      ? renderPersonCardGrid(cards, roles, {
          onOpenPerson: onOpenPerson
            ? (card) => onOpenPerson(card, card.surviving[0]?.field.key ?? null)
            : null,
          openCardKey,
          idPrefix: ROSTER_PERSON_ID_PREFIX,
          personHref,
          renderEditor: editorFor
            ? (card) =>
                renderInlinePersonEditor({
                  card,
                  openCardKey,
                  editorFor,
                  idPrefix: ROSTER_PERSON_ID_PREFIX,
                })
            : null,
        })
      : emptyPosts.length
        ? nothing
        : html`<p class="jurisdiction-section__meta">No one published here yet.</p>`}
    ${emptyPosts.map(renderEmptyPost)}
  </section>`;
}

const personPageHref = (card: PersonCard) => personUrl(card.personId);

// Display mode: organizations with someone listed or a post left empty that day, and nothing opens.
export function renderRosterDisplay(
  groups: OrganizationGroup[],
  roles: RoleOption[],
  isLoading: boolean,
  emptyPosts: EmptyPost[],
) {
  if (isLoading) return html`<p class="jurisdiction-section__meta">Loading…</p>`;
  const emptyIn = (group: OrganizationGroup) =>
    emptyPosts.filter((post) => post.organization_id === group.organization.id);
  const shown = groups.filter((group) => group.cards.length || emptyIn(group).length);
  return html`<section class="pane roster-pane">
    ${shown.length
      ? shown.map((group) =>
          renderRosterCards({
            group,
            onOpenPerson: null,
            openCardKey: null,
            editorFor: null,
            roles,
            personHref: personPageHref,
            emptyPosts: emptyIn(group),
          }),
        )
      : html`<p class="jurisdiction-section__meta">No one published here yet.</p>`}
  </section>`;
}
