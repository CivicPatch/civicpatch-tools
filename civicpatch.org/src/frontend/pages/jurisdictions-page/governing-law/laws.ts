// Where a place's law is, as lists and people say: where pipeline 1's search starts. A maintainer
// adds, re-kinds and removes them here; anyone else signed in reads the list.

import { html, nothing } from "lit-html";
import { live } from "lit-html/directives/live.js";
import { pane } from "../../../components/panel/pane.js";
import { LAW_KIND_LABEL, LAW_KINDS, type LawChange, type LawKind, type SavedLaw } from "../../../schemas/governing-law.js";
import { SOURCE_LINK_TARGET } from "../../../utils/source-links.js";
import { siteOf } from "./governing-law-model.js";
import { isWebLink, linkError, sourceOf, urlOrNull } from "./laws-model.js";

export const LAWS_ANCHOR = "laws";

const KIND_FIELD = "kind";
const URL_FIELD = "url";
const DEFAULT_KIND: LawKind = "charter";

// Each resolves true once the write is saved, so the add form clears only then.
export interface LawsHandlers {
  onAdd: (change: LawChange) => Promise<boolean>;
  onKindChange: (law: SavedLaw, kind: LawKind) => Promise<boolean>;
  onRemove: (law: SavedLaw) => Promise<boolean>;
}

const nameOf = (law: SavedLaw): string => (law.url ? siteOf(law.url) : `${LAW_KIND_LABEL[law.kind]} without a link`);

function renderKind(law: SavedLaw, canEdit: boolean, busy: boolean, handlers: LawsHandlers) {
  if (!canEdit) return html`<span class="governing-law__label">${LAW_KIND_LABEL[law.kind]}</span>`;
  // `live`: a refused change leaves the stored kind as it was, so the select is set back to it.
  return html`<select
    aria-label=${`Kind of ${nameOf(law)}`}
    ?disabled=${busy}
    .value=${live(law.kind)}
    @change=${(e: Event) => handlers.onKindChange(law, (e.target as HTMLSelectElement).value as LawKind)}
  >
    ${LAW_KINDS.map((kind) => html`<option value=${kind}>${LAW_KIND_LABEL[kind]}</option>`)}
  </select>`;
}

function renderLink(url: string | null) {
  if (isWebLink(url)) {
    return html`<a class="governing-law__fig" href=${url} target=${SOURCE_LINK_TARGET} title=${url}>${siteOf(url)}</a>`;
  }
  return html`<span class="governing-law__fig">${url ?? "no link"}</span>`;
}

function renderLaw(law: SavedLaw, canEdit: boolean, busy: boolean, handlers: LawsHandlers) {
  return html`<div class="governing-law__row">
    ${renderKind(law, canEdit, busy, handlers)} ${renderLink(law.url)}
    <span class="governing-law__fig">${sourceOf(law)}</span>
    ${canEdit
      ? html`<button
          class="btn-quiet"
          aria-label=${`Remove ${nameOf(law)}`}
          ?disabled=${busy}
          @click=${() => handlers.onRemove(law)}
        >
          Remove
        </button>`
      : nothing}
  </div>`;
}

function renderAdd(busy: boolean, handlers: LawsHandlers) {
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
    const change = { kind: fields.get(KIND_FIELD) as LawKind, url: urlOrNull(String(fields.get(URL_FIELD) ?? "")) };
    if (await handlers.onAdd(change)) form.reset();
  };
  // `?selected`, the attribute: `form.reset()` goes back to it after each add.
  return html`<form class="governing-law__row" @submit=${submit}>
    <select name=${KIND_FIELD} aria-label="Kind of the new law">
      ${LAW_KINDS.map(
        (kind) => html`<option value=${kind} ?selected=${kind === DEFAULT_KIND}>${LAW_KIND_LABEL[kind]}</option>`,
      )}
    </select>
    <input
      name=${URL_FIELD}
      type="url"
      placeholder="https://"
      aria-label="Link of the new law"
      @input=${(e: Event) => (e.target as HTMLInputElement).setCustomValidity("")}
    />
    <span></span>
    <button class="btn-quiet" type="submit" ?disabled=${busy}>Add</button>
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
        ${canEdit ? renderAdd(busy, handlers) : nothing}
      </div>
      ${error ? html`<p class="governing-law__error" role="alert">${error}</p>` : nothing}`,
    undefined,
    LAWS_ANCHOR,
  );
}
