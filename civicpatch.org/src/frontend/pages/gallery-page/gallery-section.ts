import { html } from "lit-html";
import { pane } from "../../components/panel/pane.js";

export function renderSection(title: string, content: unknown) {
  return html`
    ${pane(
      html`<b>${title}</b>`,
      null,
      html`<div class="gallery-page__stage">${content}</div>`,
      undefined,
      undefined,
      "gallery-page__section",
    )}
  `;
}
