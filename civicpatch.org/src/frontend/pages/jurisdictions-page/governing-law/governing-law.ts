// The posts pipeline 2 read out of this jurisdiction's laws, each against who holds it on the roster.

import "../../../components/panel/panel.css";
import "../../../components/person-editor/person-editor.css";
import "./governing-law.css";
import { html, nothing } from "lit-html";
import { pane } from "../../../components/panel/pane.js";
import {
  SELECTION_METHOD_LABEL,
  type GoverningLawOrganizations,
  type GoverningLawPost,
} from "../../../schemas/governing-law.js";
import { SOURCE_LINK_TARGET } from "../../../utils/source-links.js";
import { type OrganizationGroup } from "../roster-organization-grouping.js";
import { describeFilled, holderCount, postsByOrganization, quotedUrls, siteOf } from "./governing-law-model.js";

export const GOVERNING_LAW_ANCHOR = "governing-law";

export function renderField(label: string, control: unknown) {
  return html`<div class="person-editor__field">
    <div class="person-editor__label">${label}</div>
    <div class="person-editor__control">${control}</div>
  </div>`;
}

function renderSources(urls: string[]) {
  return html`<div class="governing-law__fields">
    ${urls.length
      ? renderField(
          "Sources",
          urls.map(
            (url) => html`<div>
              <a class="person-editor__readonly" href=${url} target=${SOURCE_LINK_TARGET} title=${url}>${siteOf(url)}</a>
            </div>`,
          ),
        )
      : nothing}
  </div>`;
}

function renderPost(post: GoverningLawPost, groups: OrganizationGroup[]) {
  const filled = describeFilled(holderCount(post, groups), post.maximum_memberships);
  const method = post.extras.selection_method;
  const quote = post.sources[0];
  return html`<div class="governing-law__row">
    <span class="governing-law__label">${post.label}</span>
    <span class="governing-law__fig">${method ? SELECTION_METHOD_LABEL[method] : "not stated"}</span>
    <span class="governing-law__fig"
      >${post.maximum_memberships === null ? "no number" : `up to ${post.maximum_memberships}`}</span
    >
    <span class="governing-law__fig ${filled.short ? "governing-law__fig--short" : ""}">${filled.text}</span>
    ${quote
      ? html`<details class="governing-law__quote">
          <summary>quote</summary>
          <p>"${quote.note}" <a href=${quote.url} target=${SOURCE_LINK_TARGET}>source</a></p>
        </details>`
      : nothing}
  </div>`;
}

// Nothing until pipeline 2 has read the laws: a jurisdiction it has not reached, or a state.
export function renderGoverningLaw(answer: GoverningLawOrganizations | null, groups: OrganizationGroup[]) {
  if (!answer) return nothing;
  const posts = answer.posts;
  const organizations = postsByOrganization(posts);
  const short = posts.filter((post) => holderCount(post, groups) === 0).length;
  const summary = posts.length ? `${posts.length} posts, ${short} with nobody on the roster` : "no posts quoted";
  return pane(
    html`<b>governing law</b><span class="pane__title-right">${summary}</span>`,
    null,
    html`${renderSources(quotedUrls(posts))}
      ${organizations.length
        ? html`<div class="governing-law__posts">
            ${organizations.map(
              (organization) => html`
                <div class="pane__section">${organization.organization}<span>${organization.posts.length}</span></div>
                ${organization.posts.map((post) => renderPost(post, groups))}
              `,
            )}
          </div>`
        : nothing}`,
    undefined,
    GOVERNING_LAW_ANCHOR,
  );
}
