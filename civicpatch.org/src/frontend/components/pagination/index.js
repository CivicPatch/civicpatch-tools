import "./pagination.css";
import { html } from 'lit-html';
import { renderSegmented } from "../segmented/segmented.ts";

export const PER_PAGE_OPTIONS = [25, 50, 100];

// The per-page selector is opt-in: pass `onPerPageChange` to get it, omit it when the caller
// renders its own control.
export const Pagination = ({ page, totalPages, onPrevious, onNext, perPage = null, onPerPageChange = null }) => {
  return html`
    <div class="civ-pagination">
      <button
        class="btn civ-pagination__btn"
        ?disabled=${page <= 1}
        @click=${onPrevious}
      ><i class="fa-solid fa-arrow-left"></i> Back</button>
      <span class="civ-pagination__counter">Page ${page} of ${totalPages}</span>
      <button
        class="btn civ-pagination__btn"
        ?disabled=${page >= totalPages}
        @click=${onNext}
      >Next <i class="fa-solid fa-arrow-right"></i></button>
      ${onPerPageChange ? renderSegmented(
        "Per page",
        PER_PAGE_OPTIONS.map((n) => ({ value: n, label: String(n) })),
        perPage,
        onPerPageChange,
      ) : null}
    </div>
  `;
};
