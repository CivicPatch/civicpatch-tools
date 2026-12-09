// A place's laws, one per kind, each the link to its table of contents: where pipeline 1's search starts.
// A maintainer saves and removes them here; anyone else signed in reads the list.

import { html, nothing } from "lit-html";
import { pane } from "../../../components/panel/pane.js";
import { LAW_KIND_LABEL, LAW_KINDS, type Law, type LawKind, type SavedLaw } from "../../../schemas/governing-law.js";
import { SOURCE_LINK_TARGET } from "../../../utils/source-links.js";
import { siteOf } from "./governing-law-model.js";
import { isWebLink, linkError } from "./laws-model.js";

export const LAWS_ANCHOR = "laws";

const KIND_FIELD = "kind";
const URL_FIELD = "url";
const DEFAULT_KIND: LawKind = "charter";

// Each resolves true once the write is saved, so the form clears only then.
export interface LawsHandlers {
  onSave: (law: Law) => Promise<boolean>;
  onRemove: (law: SavedLaw) => Promise<boolean>;
}

function renderLink(url: string) {
  if (isWebLink(url)) {
    return html`<a class="governing-law__fig" href=${url} target=${SOURCE_LINK_TARGET} title=${url}>${siteOf(url)}</a>`;
  }
  return html`<span class="governing-law__fig">${url}</span>`;
}

function renderLaw(law: SavedLaw, canEdit: boolean, busy: boolean, handlers: LawsHandlers) {
  return html`<div class="governing-law__row">
    <span class="governing-law__label">${LAW_KIND_LABEL[law.kind]}</span> ${renderLink(law.url)}
    <span class="governing-law__fig">${law.name ?? ""}</span>
    ${canEdit
      ? html`<button
          class="btn-quiet"
          aria-label=${`Remove ${LAW_KIND_LABEL[law.kind]}`}
          ?disabled=${busy}
          @click=${() => handlers.onRemove(law)}
        >
          Remove
        </button>`
      : nothing}
  </div>`;
}

function renderSave(busy: boolean, handlers: LawsHandlers) {
  const submit = async (e: Event) => {
    e.preventDefault();
    const form = e.target as HTMLFormElement;
    const fields = new FormData(form);
    const link = form.elements.namedItem(URL_FIELD) as HTMLInputElement;
    const refused = linkError(String(fields.get(URL_FIELD) ?? ""));
    link.setCustomValidity(refused ?? "");
    if (refused) {
      link.reportValidity();
      return;
    }
    const law = { kind: fields.get(KIND_FIELD) as LawKind, url: String(fields.get(URL_FIELD) ?? "").trim() };
    if (await handlers.onSave(law)) form.reset();
  };
  // `?selected`, the attribute: `form.reset()` goes back to it after each add.
  return html`<form class="governing-law__row" @submit=${submit}>
    <select name=${KIND_FIELD} aria-label="Kind of the law to save">
      ${LAW_KINDS.map(
        (kind) => html`<option value=${kind} ?selected=${kind === DEFAULT_KIND}>${LAW_KIND_LABEL[kind]}</option>`,
      )}
    </select>
    <input
      name=${URL_FIELD}
      type="url"
      required
      placeholder="https://"
      aria-label="Link to the law's table of contents"
      @input=${(e: Event) => (e.target as HTMLInputElement).setCustomValidity("")}
    />
    <span></span>
    <button class="btn-quiet" type="submit" ?disabled=${busy}>Save</button>
  </form>`;
}

export function renderLaws(
  laws: SavedLaw[],
  canEdit: boolean,
  busy: boolean,
  error: string | null,
  handlers: LawsHandlers,
) {
  return pane(
    html`<b>laws</b><span class="pane__title-right">${laws.length}</span>`,
    null,
    html`<div class="governing-law__rows">
        ${laws.length
          ? laws.map((law) => renderLaw(law, canEdit, busy, handlers))
          : html`<div class="governing-law__row"><span class="governing-law__fig">none yet</span></div>`}
        ${canEdit ? renderSave(busy, handlers) : nothing}
      </div>
      ${error ? html`<p class="governing-law__error" role="alert">${error}</p>` : nothing}`,
    undefined,
    LAWS_ANCHOR,
  );
}
