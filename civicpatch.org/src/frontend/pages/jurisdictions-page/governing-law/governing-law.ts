// What pipeline 1 found governs this jurisdiction, and the posts pipeline 2 read out of it, each
// against who holds it on the roster.

import "../../../components/panel/panel.css";
import "../../../components/person-editor/person-editor.css";
import "./governing-law.css";
import { html, nothing } from "lit-html";
import { pane } from "../../../components/panel/pane.js";
import {
  FOUND_BY_LABEL,
  GOVERNING_LAW_KIND_LABEL,
  SELECTION_METHOD_LABEL,
  type GoverningLaw,
  type GoverningLawOrganizations,
  type GoverningLawPost,
} from "../../../schemas/governing-law.js";
import { SOURCE_LINK_TARGET } from "../../../utils/source-links.js";
import { formatUsd } from "../../pipelines-page/pipeline-settings.js";
import { type OrganizationGroup } from "../roster-organization-grouping.js";
import { describeFilled, holderCount, postsByOrganization, quotedUrls } from "./governing-law-model.js";

const SCHEME = /^https?:\/\//;

export const GOVERNING_LAW_ANCHOR = "governing-law";

function renderField(label: string, control: unknown) {
  return html`<div class="person-editor__field">
    <div class="person-editor__label">${label}</div>
    <div class="person-editor__control">${control}</div>
  </div>`;
}

function readOn(law: GoverningLaw): string {
  const date = new Date(law.collected_at).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
  return law.cost_usd === null ? date : `${date}, ${formatUsd(law.cost_usd)}`;
}

function renderLawFields(law: GoverningLaw, urls: string[]) {
  return html`<div class="governing-law__fields">
    ${renderField(
      "Law",
      html`<span class="person-editor__readonly">${GOVERNING_LAW_KIND_LABEL[law.kind]}</span>
        ${law.classification ? html`<div class="jurisdiction-details__hint">${law.classification}</div>` : nothing}`,
    )}
    ${renderField("Found by", html`<span class="person-editor__readonly">${FOUND_BY_LABEL[law.found_by]}</span>`)}
    ${renderField("Read", html`<span class="person-editor__readonly">${readOn(law)}</span>`)}
    ${urls.length
      ? renderField(
          "Sources",
          urls.map(
            (url) => html`<div>
              <a class="person-editor__readonly" href=${url} target=${SOURCE_LINK_TARGET}>${url.replace(SCHEME, "")}</a>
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

// Nothing until pipeline 1 has run: a county or local jurisdiction it has not reached, or a state.
export function renderGoverningLaw(
  law: GoverningLaw | null,
  answer: GoverningLawOrganizations | null,
  groups: OrganizationGroup[],
) {
  if (!law) return nothing;
  const posts = answer?.posts ?? [];
  const organizations = postsByOrganization(posts);
  const short = posts.filter((post) => holderCount(post, groups) === 0).length;
  const summary = posts.length ? `${posts.length} posts, ${short} with nobody on the roster` : "posts not read yet";
  return pane(
    html`<b>governing law</b><span class="pane__title-right">${summary}</span>`,
    null,
    html`${renderLawFields(law, quotedUrls(posts))}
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
