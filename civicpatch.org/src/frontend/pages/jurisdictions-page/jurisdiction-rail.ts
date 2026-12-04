import { html, nothing, type TemplateResult } from "lit-html";
import { loginUrl } from "../../components/email-login/after-login-path.js";

export interface JurisdictionRailProps {
  pending: TemplateResult | typeof nothing;
  actions: TemplateResult;
}

// The page's rail holds what waits on a reviewer, then its actions. Its sibling pages are the page links above.
export function renderJurisdictionRail(props: JurisdictionRailProps) {
  return html`<div class="sectioned__rail">
    ${props.pending}
    <section class="rail-section">
      <div class="secnav__group">actions</div>
      ${props.actions}
    </section>
  </div>`;
}

// Signed out, the rail holds what the page links and actions give a signed-in reader.
export function renderVisitorRail(ocdid: string, activityHref: string) {
  return html`<div class="sectioned__rail jurisdiction-page__record-rail">
    <section class="public-home__links" aria-labelledby="jurisdiction-record">
      <h2 class="rail-filters__label" id="jurisdiction-record">this record</h2>
      <ul>
        <li><a href=${activityHref}>what changed</a></li>
        <li><a href=${loginUrl(`/${ocdid}`)}>report a problem</a> (sign in)</li>
      </ul>
    </section>
  </div>`;
}
