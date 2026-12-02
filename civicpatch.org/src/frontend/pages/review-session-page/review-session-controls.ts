import { html, nothing } from "lit-html";
import { component } from "haunted";

export interface Progress {
  entryNumber: number;
  hasPrev: boolean;
  resolvedEntryNumbers: Set<number>;
  savedEntryNumbers: Set<number>;
  failedEntryNumbers: Set<number>;
  frontierEntry: number;
  total: number;
}

// Where the reviewer is in the queue, and how they move around it. The actions
// that act on the card's data (publish, save, close) belong to the card, which
// owns that data — this is navigation only.
//
// The host dissolves (`display: contents`) so .review-session__step-nav is a direct
// flex item of the header; on narrow screens the header dissolves too and the
// step-nav is what stays sticky.
const BACK_EVENT = "back";
const ADVANCE_EVENT = "advance";
const NAVIGATE_TO_EVENT = "navigate-to";

const DotStatus = Object.freeze({
  CURRENT: "current",
  FAILED: "failed",
  RESOLVED: "resolved",
  SAVED: "saved",
  DEFERRED: "deferred",
  FUTURE: "future",
} as const);

type DotStatusKey = (typeof DotStatus)[keyof typeof DotStatus];

const DOT_LABEL: Record<DotStatusKey, string> = {
  [DotStatus.CURRENT]: "this entry",
  [DotStatus.FAILED]: "save failed",
  [DotStatus.RESOLVED]: "done",
  [DotStatus.SAVED]: "saved, not published",
  [DotStatus.DEFERRED]: "skipped",
  [DotStatus.FUTURE]: "not reached yet",
};

type ReviewSessionControlsHost = HTMLElement & {
  progress: Progress;
  hasSession: boolean;
  hasNext: boolean;
};

function ReviewSessionControls(host: ReviewSessionControlsHost) {
  const { progress, hasSession, hasNext } = host;
  const { entryNumber, hasPrev, resolvedEntryNumbers, savedEntryNumbers, failedEntryNumbers, frontierEntry, total } = progress ?? {};
  const displayMax = hasSession ? total : entryNumber;

  function getDotStatus(n: number): DotStatusKey {
    if (n === entryNumber) return DotStatus.CURRENT;
    if (failedEntryNumbers.has(n)) return DotStatus.FAILED;
    if (resolvedEntryNumbers.has(n)) return DotStatus.RESOLVED;
    if (savedEntryNumbers.has(n)) return DotStatus.SAVED;
    if (n <= frontierEntry) return DotStatus.DEFERRED;
    return DotStatus.FUTURE;
  }

  const handleBack = () =>
    host.dispatchEvent(new CustomEvent(BACK_EVENT, { bubbles: true, composed: true }));

  const handleAdvance = () =>
    host.dispatchEvent(new CustomEvent(ADVANCE_EVENT, { bubbles: true, composed: true }));

  const handleNavigateTo = (entry: number) =>
    host.dispatchEvent(
      new CustomEvent(NAVIGATE_TO_EVENT, { detail: { entry_number: entry }, bubbles: true, composed: true }),
    );

  // A deeplinked card has no queue to step through, but the nav still holds the
  // header's left column so the actions stay right-aligned.
  if (!hasSession) {
    return html`<div class="review-session__step-nav"></div>`;
  }

  return html`
    <div class="review-session__step-nav">
      <button class="btn-sm review-session__back-btn" @click=${handleBack} ?disabled=${!hasPrev}><i class="fa-solid fa-arrow-left"></i> Back</button>
      <span class="review-session__progress">${entryNumber} of ${displayMax}</span>
      <div class="review-session__dots">
        ${Array.from({ length: total }, (_, i) => i + 1).map((n) => {
          const status = getDotStatus(n);
          const label = `Entry ${n} of ${total}: ${DOT_LABEL[status]}`;
          return html`<button
            class="review-session__dot review-session__dot--${status}"
            aria-label=${label}
            title=${label}
            aria-current=${status === DotStatus.CURRENT ? "step" : nothing}
            ?disabled=${status === DotStatus.FUTURE || status === DotStatus.CURRENT}
            @click=${() => handleNavigateTo(n)}
          ></button>`;
        })}
      </div>
      <button class="btn-sm review-session__next-btn" @click=${handleAdvance} ?disabled=${!hasNext}>Next <i class="fa-solid fa-arrow-right"></i></button>
    </div>
  `;
}

customElements.define(
  "review-session-controls",
  component(ReviewSessionControls as unknown as () => unknown, { useShadowDOM: false }),
);
