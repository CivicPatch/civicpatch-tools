// One review card, read-only: the same diff view a review session shows, for a page that lists
// many cards and decides them in bulk. Opening a person edits the card on the review page, in a
// new tab so the list keeps its place. Everything it needs arrives on the card.

import { html } from "lit-html";
import { component } from "haunted";
import "../review-overview/review-overview.js";
import {
  buildPersonCards,
  type PersonCard,
} from "../people/person-cards.js";
import type { PersonEditorProps } from "../person-editor/person-editor.js";
import type { Post, RoleOption } from "../posts-list/posts-model.js";
import type { ReviewCard } from "../../schemas/review-card.js";
import { reviewSessionUrl } from "../../pages/review-routes.js";
import { jurisdictionOcdidToState } from "../ocdid-utils.js";

type ReviewCardBodyHost = HTMLElement & {
  card: ReviewCard | null;
  roles: RoleOption[];
};

const NOBODY_REMOVED = new Set<string>();
const NOBODY_MERGED = new Map<string, string>();
const NOBODY_OPEN = null;

// Nothing opens in place (`openCardKey` is always null), so the editor is never asked for.
function noEditor(): PersonEditorProps {
  throw new Error("a read-only review card has no editor");
}

function editOnReviewPage(card: ReviewCard) {
  const url = reviewSessionUrl(
    jurisdictionOcdidToState(card.jurisdiction_ocdid),
    card.changeset_id,
  );
  window.open(url, "_blank", "noopener");
}

export function postsOf(card: ReviewCard): Post[] {
  return card.organizations
    .flatMap((organization) => organization.posts)
    .sort((a, b) => a.label.localeCompare(b.label));
}

// The people a read-only card shows, as the review session builds them before any edit.
export function personCardsOf(card: ReviewCard): PersonCard[] {
  return buildPersonCards({
    existing: card.existing,
    currentPeople: card.proposed,
    removedIds: NOBODY_REMOVED,
    restoredIds: NOBODY_REMOVED,
    issues: card.review.issues,
  });
}

function ReviewCardBody(host: ReviewCardBodyHost) {
  const card = host.card;
  if (!card) return html``;

  const cards = personCardsOf(card);

  return html`
    <review-overview
      .cards=${cards}
      .isReadOnly=${true}
      .onOpenPerson=${() => editOnReviewPage(card)}
      .openCardKey=${NOBODY_OPEN}
      .editorFor=${noEditor}
      .posts=${postsOf(card)}
      .roles=${host.roles}
      .claims=${card.claims}
      .overriddenSourceValues=${card.overridden_source_values}
      .organizations=${card.organizations}
      .sources=${card.sources}
      .organizationsRead=${card.organizations_read}
      .mergedInto=${NOBODY_MERGED}
    ></review-overview>
  `;
}

customElements.define(
  "civ-review-card-body",
  component(ReviewCardBody as unknown as () => unknown, { useShadowDOM: false }),
);
