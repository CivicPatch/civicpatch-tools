// The Queue's page of cards: pick some, then publish or dismiss them together. Each card is the
// same read-only diff a review session shows.

import { html } from "lit-html";
import { component } from "haunted";
import { ref } from "lit/directives/ref.js";
import "../../components/panel/panel.css";
import { personCardsOf } from "../../components/review-card-body/review-card-body.js";
import { Pagination } from "../../components/pagination/index.js";
import {
  jurisdictionOcdidToPath,
  jurisdictionOcdidToState,
} from "../../components/ocdid-utils.js";
import { PersonStatus } from "../../components/people/person-cards.js";
import { tallyOf, type TallyEntry } from "../../components/review-overview/overview-model.js";
import { reviewSessionUrl } from "../review-routes.js";
import { usePagerRef } from "../../hooks/use-pager-ref.js";
import { useEveryRole } from "../../hooks/use-jurisdiction-roles.js";
import { hostDispatch } from "../../utils/host-dispatch.js";
import { toggleSelection } from "../../utils/toggle-selection.js";
import type { ReviewCard } from "../../schemas/review-card.js";

const SELECTION_EVENT = "selection-change";
const PUBLISH_EVENT = "publish-selection";
const DISMISS_EVENT = "dismiss-selection";

// Mirrors `review_pool.list_open_changesets`' row, which `with-data` merges with the card.
export type QueueRow = ReviewCard & {
  created_at: string;
  issue_count: number;
  jurisdiction: { ocdid: string; name: string | null; path: string };
  pr: { url: string | null; status: string };
};

type BulkReviewListHost = HTMLElement & {
  rows: QueueRow[];
  selected: string[];
  busy: boolean;
  loading: boolean;
  error: string | null;
  page: number;
  perPage: number;
  totalPages: number;
  onPageChange: (page: number) => void;
  onPerPageChange: (perPage: number) => void;
};

const tallyOfRow = (row: QueueRow) => tallyOf(personCardsOf(row));

const countOf = (tallies: TallyEntry[][], keep: (entry: TallyEntry) => boolean) =>
  tallies.flat().filter(keep).reduce((sum, entry) => sum + entry.count, 0);

function renderFacts(rows: QueueRow[]) {
  const tallies = rows.map(tallyOfRow);
  const facts = [
    { n: rows.length, label: rows.length === 1 ? "card" : "cards" },
    { n: countOf(tallies, (entry) => entry.status !== PersonStatus.UNCHANGED), label: "people changed" },
    { n: countOf(tallies, (entry) => entry.status === PersonStatus.REMOVED), label: "not found in scrape" },
  ];
  return html`
    <p class="bulk-review__facts">
      ${facts.map(
        (fact) => html`<span><span class="bulk-review__n">${fact.n}</span> ${fact.label}</span>`,
      )}
    </p>
    <p class="bulk-review__note">
      Publish sends every selected card live at once. A card with an issue should be opened in
      review first.
    </p>
  `;
}

function renderTally(tally: TallyEntry[]) {
  return tally.map(
    (entry) => html`<span class="review-row__badge review-row__badge--${entry.status}"
      >${entry.count} ${entry.label}</span
    >`,
  );
}

function BulkReviewList(host: BulkReviewListHost) {
  const { listRef, scrollToTop } = usePagerRef();
  const roles = useEveryRole();

  if (host.loading) return html`<div>Loading...</div>`;
  if (host.error) return html`<div>Error: ${host.error}</div>`;

  const everything = host.rows.map((row) => row.changeset_id);
  const allSelected =
    everything.length > 0 && everything.every((id) => host.selected.includes(id));

  const select = (selected: string[]) => hostDispatch(host, SELECTION_EVENT, { selected });
  const handleToggleAll = () => select(allSelected ? [] : everything);
  const handlePublish = () =>
    hostDispatch(host, PUBLISH_EVENT, { changeset_ids: host.selected });
  const handleDismiss = () =>
    hostDispatch(host, DISMISS_EVENT, { changeset_ids: host.selected });

  // Built once so Next/Previous re-orients to the top of the section either way — clicking
  // the bottom pager most often leaves the reader below what just changed above them.
  const pager = Pagination({
    page: host.page,
    totalPages: host.totalPages,
    onPrevious: () => {
      host.onPageChange(host.page - 1);
      scrollToTop();
    },
    onNext: () => {
      host.onPageChange(host.page + 1);
      scrollToTop();
    },
    perPage: host.perPage,
    onPerPageChange: host.onPerPageChange,
  });

  const actions = html`
    <div class="bulk-review__actions">
      <label class="bulk-review__pick">
        <input
          type="checkbox"
          .checked=${allSelected}
          ?disabled=${host.busy || !everything.length}
          @change=${handleToggleAll}
        />
        <span>${allSelected ? "Deselect all" : "Select all"}</span>
      </label>
      <button
        type="button"
        class="btn-sm"
        ?disabled=${!host.selected.length || host.busy}
        @click=${handlePublish}
      >
        Publish
      </button>
      <button
        type="button"
        class="btn-sm destructive"
        ?disabled=${!host.selected.length || host.busy}
        @click=${handleDismiss}
      >
        Dismiss
      </button>
    </div>
  `;

  const card = (row: QueueRow) => html`
    <section class="bulk-review__card">
      <header class="bulk-review__card-header">
        <label class="bulk-review__pick">
          <input
            type="checkbox"
            aria-label=${`Select ${row.jurisdiction.name ?? row.jurisdiction.ocdid}`}
            .checked=${host.selected.includes(row.changeset_id)}
            ?disabled=${host.busy}
            @change=${() => select(toggleSelection(host.selected, row.changeset_id))}
          />
        </label>
        <a
          class="bulk-review__place"
          href="/${jurisdictionOcdidToPath(row.jurisdiction.path)}"
          target="_blank"
          rel="noopener"
          >${row.jurisdiction.name ?? row.jurisdiction.ocdid}</a
        >
        ${renderTally(tallyOfRow(row))}
        ${row.issue_count
          ? html`<span class="bulk-review__issues">
              ${row.issue_count} ${row.issue_count === 1 ? "issue" : "issues"}
            </span>`
          : null}
        <span class="bulk-review__links">
          ${row.pr.url
            ? html`<a href=${row.pr.url} target="_blank" rel="noopener">published data</a>`
            : null}
          <a
            href=${reviewSessionUrl(jurisdictionOcdidToState(row.jurisdiction_ocdid), row.changeset_id)}
            target="_blank"
            rel="noopener"
            >open in review</a
          >
        </span>
      </header>
      <civ-review-card-body .card=${row} .roles=${roles}></civ-review-card-body>
    </section>
  `;

  if (host.rows.length === 0) return html`<p class="bulk-review__note">Nothing awaiting review.</p>`;
  return html`<div class="bulk-review__list" ${ref(listRef)}>
    ${renderFacts(host.rows)} ${actions}
    <div class="bulk-review__cards">${host.rows.map(card)}</div>
    ${actions} ${pager}
  </div>`;
}

customElements.define(
  "bulk-review-list",
  component(BulkReviewList as unknown as () => unknown, { useShadowDOM: false }),
);
