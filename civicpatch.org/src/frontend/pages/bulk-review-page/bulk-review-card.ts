// One Queue card, compact: a line per person with only what publishing would change. The full
// diff and editing stay on the review page the card links to.

import { html, nothing } from "lit-html";
import "../../components/person-image.js";
import {
  personCardsOf,
  postsOf,
} from "../../components/review-card-body/review-card-body.js";
import {
  DEPARTING,
  movedNote,
  personOf,
  type PersonCard,
} from "../../components/people/person-cards.js";
import { type PostRole } from "../../components/people/person-card-grid-model.js";
import { type Post } from "../../components/posts-list/posts-model.js";
import {
  FieldReason,
  isImage,
  type ScalarDiffState,
  type SurvivingField,
} from "../../components/fields/field-model.js";
import { POST_FIELD } from "../../components/fields/field-schema.js";
import { renderFieldValueDiff } from "../../components/review-overview/field-diff.js";
import { renderAttention, renderSources } from "../../components/review-overview/diff-card.js";
import {
  DEPARTING_SECTION_LABEL,
  UNPLACED_SECTION_LABEL,
} from "../../components/review-overview/review-overview.js";
import {
  organizationMeta,
  sectionsByOrganization,
  sourceMapFor,
  STATUS_BADGE,
  tallyOf,
  visibleFields,
  type SourceMap,
  type TallyEntry,
} from "../../components/review-overview/overview-model.js";
import {
  jurisdictionOcdidToPath,
  jurisdictionOcdidToState,
} from "../../components/ocdid-utils.js";
import { reviewSessionUrl } from "../review-routes.js";
import type { QueueRow } from "./bulk-review-list.js";

const NAME_FIELD = "name";
const AVATAR_SIZE = "var(--row-photo)";

// The avatar already shows the photo, so its field says only what happened to it.
const PHOTO_CHANGE: Record<ScalarDiffState, string> = {
  same: "unchanged",
  added: "new",
  changed: "changed",
  cleared: "removed",
};

export interface BulkReviewCardProps {
  row: QueueRow;
  roleOrder: string[];
  selected: boolean;
  busy: boolean;
  onToggle: () => void;
}

export const tallyOfRow = (row: QueueRow) => tallyOf(personCardsOf(row));

function renderTally(tally: TallyEntry[]) {
  return tally.map(
    (entry) => html`<span class="review-row__badge review-row__badge--${entry.status}"
      >${entry.count} ${entry.label}</span
    >`,
  );
}

function renderHeader(props: BulkReviewCardProps) {
  const { row } = props;
  const place = row.jurisdiction.name ?? row.jurisdiction.ocdid;
  return html`<header class="bulk-review__card-header">
    <label class="bulk-review__pick bulk-review__pick--card">
      <input
        class="bulk-review__input"
        type="checkbox"
        aria-label=${`Select ${place}`}
        .checked=${props.selected}
        ?disabled=${props.busy}
        @change=${props.onToggle}
      />
    </label>
    <a
      class="bulk-review__place"
      href="/${jurisdictionOcdidToPath(row.jurisdiction.path)}"
      target="_blank"
      rel="noopener"
      >${place}</a
    >
    ${renderTally(tallyOfRow(row))}
    ${row.issue_count
      ? html`<span class="review-row__attn review-row__attn--issue">
          ${row.issue_count} ${row.issue_count === 1 ? "issue" : "issues"}
        </span>`
      : nothing}
    <span class="bulk-review__links">
      ${row.pr.url
        ? html`<a href=${row.pr.url} target="_blank" rel="noopener">published data</a>`
        : nothing}
      <a
        href=${reviewSessionUrl(jurisdictionOcdidToState(row.jurisdiction_ocdid), row.changeset_id)}
        target="_blank"
        rel="noopener"
        >open in review</a
      >
    </span>
  </header>`;
}

// The post sits in its own column, and the name is the row's heading unless it changed.
const isInlineField = (surviving: SurvivingField) =>
  surviving.field.key !== POST_FIELD &&
  (surviving.field.key !== NAME_FIELD || surviving.state === "changed");

function renderValues(card: PersonCard) {
  if (DEPARTING.has(card.status)) {
    return html`<span class="review-row__badge review-row__badge--${card.status}"
      >${STATUS_BADGE[card.status]}</span
    >`;
  }
  return visibleFields(card)
    .filter(isInlineField)
    .map(
      (surviving) => html`<span
        class="bulk-person__value ${surviving.reason === FieldReason.ISSUE
          ? "bulk-person__value--issue"
          : ""}"
      >
        <span class="bulk-person__key">${surviving.field.label.toLowerCase()}</span>
        ${isImage(surviving.field)
          ? PHOTO_CHANGE[surviving.state]
          : renderFieldValueDiff(surviving.field, surviving.state, card.oldRecord, card.newRecord)}
      </span>`,
    );
}

function renderOffice(card: PersonCard, office: PostRole | null, posts: Post[]) {
  const moved = movedNote(card, posts);
  if (moved) {
    return html`<del>${moved.from}</del><span class="bulk-person__arrow" aria-hidden="true">→</span
      >${moved.to}`;
  }
  if (!office) return nothing;
  return [office.post_label, office.membership_label].filter(Boolean).join(", ");
}

function renderPerson(
  card: PersonCard,
  office: PostRole | null,
  posts: Post[],
  sources: SourceMap,
) {
  const record = personOf(card);
  return html`<li class="bulk-person review-row--${card.status}">
    <span class="pc-av">
      <person-image .person=${record ?? {}} .size=${AVATAR_SIZE}></person-image>
    </span>
    <span class="bulk-person__name">${record?.name || "(unnamed)"} ${renderAttention(card, [])}</span>
    <span class="bulk-person__office">${renderOffice(card, office, posts)}</span>
    <span class="bulk-person__values">${renderValues(card)}</span>
    <span class="bulk-person__sources">${renderSources(card, sources)}</span>
  </li>`;
}

function renderGroup(heading: string, people: unknown[]) {
  if (!people.length) return nothing;
  return html`<section class="bulk-review__organization">
    <h4 class="bulk-review__organization-title">${heading}</h4>
    <ul class="bulk-review__people">${people}</ul>
  </section>`;
}

function renderBody(row: QueueRow, roleOrder: string[]) {
  const cards = personCardsOf(row);
  const posts = postsOf(row);
  const sources = sourceMapFor(cards, row.sources);
  const sections = sectionsByOrganization(
    cards,
    roleOrder,
    row.organizations.map((organization) => organization.id),
  );
  const organizations = sections.organizations.map((section) => {
    const entries = [...section.ranked.flatMap((group) => group.people), ...section.unmatched];
    const name =
      row.organizations.find((organization) => organization.id === section.organizationId)
        ?.name ?? row.jurisdiction.name ?? "";
    const meta = organizationMeta(section.organizationId, entries, row.organizations_read, sources);
    return renderGroup(
      `${name}, ${meta}`,
      entries.map((entry) => renderPerson(entry.card, entry.office, posts, sources)),
    );
  });
  const withoutOffice = (heading: string, people: PersonCard[]) =>
    renderGroup(
      heading,
      people.map((card) => renderPerson(card, null, posts, sources)),
    );
  return html`${organizations}
  ${withoutOffice(DEPARTING_SECTION_LABEL, sections.departing)}
  ${withoutOffice(UNPLACED_SECTION_LABEL, sections.unplaced)}`;
}

export function renderBulkReviewCard(props: BulkReviewCardProps) {
  return html`<section class="bulk-review__card">
    ${renderHeader(props)} ${renderBody(props.row, props.roleOrder)}
  </section>`;
}
