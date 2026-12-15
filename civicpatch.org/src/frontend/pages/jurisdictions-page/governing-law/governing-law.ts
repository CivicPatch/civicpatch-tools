// The posts pipeline 2 read out of this jurisdiction's laws, each against who holds it on the roster.

import "../../../components/panel/panel.css";
import "../../../components/person-editor/person-editor.css";
import "./governing-law.css";
import { html, nothing } from "lit-html";
import { pane } from "../../../components/panel/pane.js";
import { popup } from "../../../components/popup/popup.js";
import { popupAnchors } from "../../../components/popup/popup-model.js";
import {
  SELECTION_METHOD_LABEL,
  type GoverningLawOrganizations,
  type GoverningLawPost,
  type GoverningLawSource,
  type GovernmentFormSummary,
} from "../../../schemas/governing-law.js";
import { SOURCE_LINK_TARGET } from "../../../utils/source-links.js";
import { type OrganizationGroup } from "../roster-organization-grouping.js";
import { heldLine, holderCount, postsByOrganization, quotedUrls, quotesLabel, siteOf } from "./governing-law-model.js";
import { type GovernmentFormState } from "./use-government-form.js";

export const GOVERNING_LAW_ANCHOR = "governing-law";

export function renderField(label: string, control: unknown) {
  return html`<div class="person-editor__field">
    <div class="person-editor__label">${label}</div>
    <div class="person-editor__control">${control}</div>
  </div>`;
}

function renderSources(urls: string[]) {
  if (!urls.length) return nothing;
  return html`<div class="governing-law__row">
    <span class="governing-law__label">Sources</span>
    <span class="governing-law__law">
      ${urls.map((url) => html`<a href=${url} target=${SOURCE_LINK_TARGET} title=${url}>${siteOf(url)}</a>`)}
    </span>
    <span></span>
  </div>`;
}

function renderQuotes(post: GoverningLawPost, id: string) {
  return html`<button
      type="button"
      class="pane__title-link jurisdiction-details__edit"
      style=${popupAnchors(id).trigger}
      popovertarget=${id}
      aria-label=${`Quotes for ${post.label}`}
    >
      ${quotesLabel(post.sources.length)}
    </button>
    ${popup(
      id,
      "governing-law__quotes",
      html`<ol>
        ${post.sources.map(
          (quote) => html`<li>
            <blockquote>"${quote.note}"</blockquote>
            <a href=${quote.url} target=${SOURCE_LINK_TARGET} title=${quote.url}
              >${siteOf(quote.url)} <i class="fa-solid fa-arrow-up-right-from-square" aria-hidden="true"></i
            ></a>
          </li>`,
        )}
      </ol>`,
      null,
    )}`;
}

function renderPost(post: GoverningLawPost, groups: OrganizationGroup[], quotesId: string) {
  const held = heldLine(holderCount(post, groups), post.maximum_memberships);
  const method = post.extras.selection_method;
  return html`<div class="governing-law__row">
    <span class="governing-law__label">${post.label}</span>
    <span class="governing-law__fig">${method ? SELECTION_METHOD_LABEL[method] : "not stated"}</span>
    <span class="governing-law__fig ${held.short ? "governing-law__fig--short" : ""}">${held.text}</span>
    ${renderQuotes(post, quotesId)}
  </div>`;
}

export interface GoverningLawView {
  answer: GoverningLawOrganizations | null;
  groups: OrganizationGroup[];
  form: GovernmentFormSummary | null;
  formOptions: GovernmentFormSummary[];
  formQuote: GoverningLawSource | null;
  canEdit: boolean;
  formState: GovernmentFormState;
}

const FORM_EDITOR_ID = "government-form-edit";

function renderFormTrigger(saving: boolean) {
  if (saving) {
    return html`<button type="button" class="pane__title-link jurisdiction-details__edit" style=${popupAnchors(FORM_EDITOR_ID).trigger}>
      Saving…
    </button>`;
  }
  return html`<button
    type="button"
    class="pane__title-link jurisdiction-details__edit"
    style=${popupAnchors(FORM_EDITOR_ID).trigger}
    popovertarget=${FORM_EDITOR_ID}
    aria-label="Edit the government form"
  >
    edit
  </button>`;
}

// Invariant: "Not known" only while nothing is saved: a saved form can be changed, not cleared.
function renderFormEditor(view: GoverningLawView) {
  const selected = view.form?.value ?? "";
  const change = (e: Event) => {
    const select = e.target as HTMLSelectElement;
    (select.closest("[popover]") as HTMLElement).hidePopover();
    view.formState.onChange(select.value);
  };
  return popup(
    FORM_EDITOR_ID,
    "law-edit",
    html`<div class="jurisdiction-details__fields">
      ${renderField(
        "form",
        html`<select aria-label="Government form" @change=${change}>
          ${selected ? nothing : html`<option value="" selected>Not known</option>`}
          ${view.formOptions.map(
            (option) => html`<option value=${option.value} .selected=${option.value === selected}>${option.name}</option>`,
          )}
        </select>`,
      )}
    </div>`,
    null,
  );
}

function renderForm(view: GoverningLawView, sourceUrls: string[]) {
  const editable = view.canEdit && view.formOptions.length > 0;
  return html`<div class="governing-law__rows governing-law__laws">
      <div class="governing-law__row">
        <span class="governing-law__label">Form</span>
        <span class="governing-law__law"
          ><span
            >${view.form
              ? html`<span title=${view.form.description}>${view.form.name}</span>`
              : html`<span class="jurisdiction-details__none">none</span>`}
            ${view.formQuote
              ? html`<a href=${view.formQuote.url} target=${SOURCE_LINK_TARGET} title=${view.formQuote.note}
                  >source <i class="fa-solid fa-arrow-up-right-from-square" aria-hidden="true"></i
                ></a>`
              : nothing}</span
          ></span
        >
        ${editable ? html`${renderFormTrigger(view.formState.saving)}${renderFormEditor(view)}` : html`<span></span>`}
      </div>
      ${renderSources(sourceUrls)}
    </div>
    ${view.formState.error ? html`<p class="governing-law__error" role="alert">${view.formState.error}</p>` : nothing}`;
}

// Constraint: nothing at all only when pipeline 2 has read nothing and the place has no form to pick, as a state.
export function renderGoverningLaw(view: GoverningLawView) {
  const { answer, groups } = view;
  if (!answer && !view.formOptions.length) return nothing;
  const posts = answer?.posts ?? [];
  const organizations = postsByOrganization(posts);
  const short = posts.filter((post) => holderCount(post, groups) === 0).length;
  const summary = posts.length ? `${posts.length} posts, ${short} with nobody on the roster` : "no posts quoted";
  return pane(
    html`<b>governing law</b><span class="pane__title-right">${answer ? summary : nothing}</span>`,
    null,
    html`${renderForm(view, quotedUrls(posts))}
      ${organizations.length
        ? html`<div class="governing-law__posts">
            ${organizations.map(
              (organization, organizationIndex) => html`
                <div class="pane__section">${organization.organization}<span>${organization.posts.length}</span></div>
                ${organization.posts.map((post, postIndex) =>
                  renderPost(post, groups, `quotes-${organizationIndex}-${postIndex}`),
                )}
              `,
            )}
          </div>`
        : nothing}`,
    undefined,
    GOVERNING_LAW_ANCHOR,
  );
}
