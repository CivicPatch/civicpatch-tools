import { html, nothing } from "lit-html";
import "./blocker-list.css";
import type { BlockingError } from "../people/person-cards.js";

// On screen, not in a button's title: a disabled button's title reaches neither touch nor keyboard.
export function renderBlockerList(blockers: BlockingError[], beforeWhat: string) {
  if (!blockers.length) return nothing;
  return html`<div class="blocker-list">
    <strong>${blockers.length} to fix before ${beforeWhat}</strong>
    <ul>
      ${blockers.map(
        (blocker) => html`<li>${blocker.name}, ${blocker.fieldLabel}: ${blocker.message}</li>`,
      )}
    </ul>
  </div>`;
}
