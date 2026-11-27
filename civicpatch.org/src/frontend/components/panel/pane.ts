import { html, nothing, TemplateResult } from "lit-html";
import type { DirectiveResult } from "lit-html/directive.js";

export function pane(
  title: TemplateResult | string,
  foot: TemplateResult | string | null,
  body: TemplateResult | string,
  attributes?: DirectiveResult,
  id?: string,
  className?: string,
) {
  return html`<section class="pane ${className ?? ""}" id=${id ?? nothing} ${attributes ?? nothing}>
    <div class="pane__title">${title}</div>
    ${body}
    ${foot ? html`<div class="pane__foot">${foot}</div>` : nothing}
  </section>`;
}
