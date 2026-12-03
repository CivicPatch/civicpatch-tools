import { html, type TemplateResult } from "lit-html";

export interface JurisdictionRailProps {
  actions: TemplateResult;
}

// The page's rail holds its actions. Its sibling pages are the page links above.
export function renderJurisdictionRail(props: JurisdictionRailProps) {
  return html`<div class="sectioned__rail">
    <div class="secnav__group">actions</div>
    ${props.actions}
  </div>`;
}
