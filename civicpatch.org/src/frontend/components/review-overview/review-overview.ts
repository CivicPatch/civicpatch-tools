import { html, nothing } from "lit-html";
import { component } from "haunted";
import "../person-image.js";
import "../panel/panel.css";
import "../people/person-card-grid.css";
import "./review-overview.css";
import { type PersonEditorProps } from "../person-editor/person-editor.js";
import { type Post, type RoleOption } from "../posts-list/posts-model.js";
import { renderEditorItem, renderRoleGroup } from "../people/person-card-grid.js";
import {
  cardKey,
  personOf,
  type PersonCard,
} from "../people/person-cards.js";
import { type PersonClaim } from "../person-editor/field-provenance.js";
import {
  rowLabel,
  renderDiffCard,
  renderFold,
  renderInlineEditor,
} from "./diff-card.js";
import {
  runsOf,
  foundNobody,
  organizationMeta,
  withMergesStaying,
  sectionsByOrganization,
  sourceMapFor,
  tallyOf,
  newPostMessages,
  NEW_POST_LABEL,
  type CardInOrganization,
  type SourceMap,
} from "./overview-model.js";
import { type ReviewSource } from "../../schemas/review-card.js";

export interface ReviewOverviewProps {
  cards: PersonCard[];
  // The card's sources and the organizations this scrape read: without them a section cannot
  // say that its people are older evidence.
  sources?: ReviewSource[];
  organizationsRead?: string[];
  isReadOnly: boolean;
  onOpenPerson: (card: PersonCard, fieldKey: string | null) => void;
  onAdd?: () => void;
  openCardKey: string | null;
  editorFor: (card: PersonCard) => PersonEditorProps;
  posts: Post[];
  roles: RoleOption[];
  claims: Record<string, PersonClaim[]>;
  overriddenSourceValues: Record<string, Record<string, unknown>>;
  // Named so a section heading can say whose roster it is. A proposal names its organization by
  // id only, and an id is not a heading.
  organizations?: { id: string; name: string }[];
  // Absorbed id to survivor id: a merged-away row says who absorbed it, not that it left.
  mergedInto: Map<string, string>;
}

// Issue chips an organization's heading says once, so its rows leave them out.
export type CardProps = ReviewOverviewProps & { hiddenIssueTypes: string[] };

const UNMATCHED_SECTION_LABEL = "Unmatched role";
export const DEPARTING_SECTION_LABEL = "Not found or removed";
export const UNPLACED_SECTION_LABEL = "No office yet";
// How many departing cards show in full before the rest collapse to name chips — the same
// "less detail up front, not click-through-first" idea `runsOf`'s fold already uses for a
// long run of unchanged people, applied to a long run of dropped ones instead.
const DEPARTING_SHOWN = 2;

function renderTally(cards: PersonCard[]) {
  const tally = tallyOf(cards);
  if (!tally.length) return nothing;
  return html`
    <div class="review-overview__tally">
      ${tally.map(
        (entry) => html`<span
          class="review-row__badge review-row__badge--${entry.status}"
          >${entry.count} ${entry.label}</span
        >`,
      )}
    </div>
  `;
}

const editorAfter = (card: PersonCard, props: CardProps) =>
  cardKey(card) === props.openCardKey
    ? renderEditorItem(renderInlineEditor(card, props))
    : nothing;

// Runs of folded strips and full diff cards; `runsOf` ends a run at the open card, so its editor
// follows the run.
function renderCardRuns(
  cards: PersonCard[],
  props: CardProps,
  sources: SourceMap,
) {
  return runsOf(cards, props.openCardKey).map((run) => {
    const rendered = run.folded
      ? html`<li class="review-overview__strip">
          <ul class="review-overview__run">
            ${run.cards.map((card) => html`<li>${renderFold(card, props)}</li>`)}
          </ul>
        </li>`
      : run.cards.map((card) => renderDiffCard(card, props, sources));
    return html`${rendered}${editorAfter(run.cards[run.cards.length - 1], props)}`;
  });
}

function renderSection(
  heading: string,
  entries: CardInOrganization[],
  props: CardProps,
  sources: SourceMap,
) {
  return renderRoleGroup(heading, entries, (subset: CardInOrganization[]) =>
    renderCardRuns(subset.map((entry) => entry.card), props, sources),
  );
}

// A long "dropped" list shows the same way a long unchanged run does elsewhere — a couple in
// full, the rest collapsed — except to name chips rather than a fold strip, since a departing
// person has no fields left worth previewing at a glance the way an unchanged one's post does.
function renderDepartingChips(cards: PersonCard[], props: CardProps) {
  return html`<p class="review-overview__more">
    +${cards.length} more removed —
    ${cards.map(
      (card, i) => html`${i > 0 ? ", " : ""}<button
        class="review-overview__chip"
        aria-label=${rowLabel(card)}
        @click=${() => props.onOpenPerson(card, null)}
        >${personOf(card)?.name || "(unnamed)"}</button
      >`,
    )}
  </p>`;
}

/** Somebody a reviewer just added, before they have been given an office. Their own group, at
 * the end: they used to sit with the departing, where "not found" read as a verdict on a person
 * who had just arrived.
 *
 * A plain list of cards, so `renderRoleGroup` serves it; departing has its own shape. */
function renderUnplacedSection(
  cards: PersonCard[],
  props: CardProps,
  sources: SourceMap,
) {
  return renderRoleGroup(UNPLACED_SECTION_LABEL, cards, (subset: PersonCard[]) =>
    subset.map((card) => html`${renderDiffCard(card, props, sources)}${editorAfter(card, props)}`),
  );
}

// Its own shape, full cards then chips, so not `renderRoleGroup`. A chip has no row, so its
// editor follows the chips.
function renderDepartingSection(
  cards: PersonCard[],
  props: CardProps,
  sources: SourceMap,
) {
  if (!cards.length) return nothing;
  const shown = cards.slice(0, DEPARTING_SHOWN);
  const rest = cards.slice(DEPARTING_SHOWN);
  const openInRest = rest.find((card) => cardKey(card) === props.openCardKey);
  return html`
    <section class="rgroup">
      <h3 class="rgrouphead">
        ${DEPARTING_SECTION_LABEL} <span class="sub">${cards.length}</span>
      </h3>
      <ul class="rgrid" aria-label="${shown.length} people">
        ${shown.map((card) => html`${renderDiffCard(card, props, sources)}${editorAfter(card, props)}`)}
      </ul>
      ${rest.length ? renderDepartingChips(rest, props) : nothing}
      ${openInRest ? renderInlineEditor(openInRest, props) : nothing}
    </section>
  `;
}

/** One organization's roster, headed the way the jurisdiction page heads its own (`.pane`,
 * `pane__title`), with the roles inside it. */
function renderOrganization(
  organizationId: string,
  entries: CardInOrganization[],
  ranked: { roleLabel: string; people: CardInOrganization[] }[],
  unmatched: CardInOrganization[],
  props: CardProps,
  sources: SourceMap,
) {
  const name =
    props.organizations?.find((organization) => organization.id === organizationId)?.name ??
    "This jurisdiction";
  const newPosts = newPostMessages(entries.map((entry) => entry.card));
  const cardProps = { ...props, hiddenIssueTypes: newPosts.length ? [NEW_POST_LABEL] : [] };
  return html`
    <section class="pane review-overview__organization">
      <div class="pane__title">
        <b>${name}</b>
        <span class="jurisdiction-section__meta">
          ${organizationMeta(
            organizationId,
            withMergesStaying(entries, props.mergedInto),
            props.organizationsRead ?? [],
            sources,
          )}
        </span>
        ${newPosts.map((message) => html`<span class="review-row__attn review-row__attn--issue">${message}</span>`)}
      </div>
      <div class="rgroup-list">
        ${ranked.map((group) =>
          renderSection(group.roleLabel, group.people, cardProps, sources),
        )}
        ${renderSection(UNMATCHED_SECTION_LABEL, unmatched, cardProps, sources)}
      </div>
    </section>
  `;
}

function ReviewOverview(props: ReviewOverviewProps) {
  const { cards, isReadOnly, onAdd, roles } = props;
  const cardProps: CardProps = { ...props, hiddenIssueTypes: [] };
  const list = cards ?? [];
  const sources = sourceMapFor(list, props.sources);
  const roleOrder = roles.map((role) => role.id);
  const sections = sectionsByOrganization(
    list,
    roleOrder,
    (props.organizations ?? []).map((organization) => organization.id),
  );

  return html`
    <div class="review-overview">
      ${renderTally(list.filter((card) => !props.mergedInto.has(card.personId)))}
      ${list.length
        ? html`<div class="rgroup-list">
            ${sections.organizations.map((organization) =>
              renderOrganization(
                organization.organizationId,
                [...organization.ranked.flatMap((group) => group.people), ...organization.unmatched],
                organization.ranked,
                organization.unmatched,
                cardProps,
                sources,
              ),
            )}
            ${renderDepartingSection(sections.departing, cardProps, sources)}
            ${renderUnplacedSection(sections.unplaced, cardProps, sources)}
            ${!isReadOnly && onAdd
              ? html`<button class="review-row review-row--ghost" @click=${onAdd}>
                  <span aria-hidden="true">+</span>
                  <span>Add a person</span>
                </button>`
              : nothing}
          </div>`
        : html`<p class="review-overview__empty">
            This card has no officials.
          </p>`}
    </div>
  `;
}

customElements.define(
  "review-overview",
  component(ReviewOverview as unknown as () => unknown, {
    useShadowDOM: false,
  }),
);
