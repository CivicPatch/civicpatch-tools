import { html, type TemplateResult } from "lit-html";
import "../panel/panel.css";
import "./inline-detail.css";

// The class for the row a detail belongs to, tinted while the detail is open.
export const INLINE_DETAIL_OWNER = "inline-detail-owner";

// The class for a sideways-scrolling list whose details stay in view.
export const INLINE_DETAIL_SCROLLER = "inline-detail-scroller";

// The demo's detail opened under its row instead of in a popup. It never takes focus.
export function renderInlineDetail(
  title: string,
  closeLabel: string,
  onClose: () => void,
  body: TemplateResult,
): TemplateResult {
  return html`
    <div class="inline-detail" role="region" aria-label=${title}>
      <div class="inline-detail__head">
        <span>${title}</span>
        <button type="button" class="pane__title-link" @click=${onClose}>${closeLabel}</button>
      </div>
      ${body}
    </div>
  `;
}
