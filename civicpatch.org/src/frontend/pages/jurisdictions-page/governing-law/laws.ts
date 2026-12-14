// A place's laws, grouped under its state's and its own, each the link to its table of contents: where
// pipeline 1's search starts. A maintainer sets a link, or sends the law's text, from each row's popup.

import { html, nothing } from "lit-html";
import { stateLabelForCode } from "../../../components/ocdid-utils.js";
import { pane } from "../../../components/panel/pane.js";
import { popup } from "../../../components/popup/popup.js";
import { popupAnchors } from "../../../components/popup/popup-model.js";
import {
  LAW_KIND_LABEL,
  type LawKind,
  type LawRead,
  type SavedLaw,
} from "../../../schemas/governing-law.js";
import {
  OBTAINED_HOW_LABEL,
  OBTAINED_HOWS,
  type Document,
  type ObtainedHow,
} from "../../../schemas/documents.js";
import { SOURCE_LINK_TARGET } from "../../../utils/source-links.js";
import { municipalitiesUrl } from "../../municipalities-page/municipalities-routes.js";
import { renderField } from "./governing-law.js";
import {
  isWebLink,
  lawSlots,
  lawPageUrl,
  lawStatus,
  lawTitle,
  linkError,
  textLine,
  textOf,
  type LawSlot,
} from "./laws-model.js";
import type { LawsHandlers, Upload } from "./use-laws.js";

export const LAWS_ANCHOR = "laws";

const URL_FIELD = "url";
const FILE_FIELD = "file";
const OBTAINED_HOW_FIELD = "obtained_how";

export interface LawsView {
  placeName: string;
  stateCode: string;
  kinds: LawKind[];
  laws: SavedLaw[];
  stateLaws: SavedLaw[];
  reads: LawRead[];
  documents: Document[] | null;
  documentsError: string | null;
  saving: LawKind[];
  errors: Partial<Record<LawKind, string>>;
  canEdit: boolean;
  handlers: LawsHandlers;
}

const editorId = (kind: LawKind) => `law-edit-${kind}`;

const readOf = (reads: LawRead[], law: SavedLaw) =>
  reads.find((read) => read.law_id === law.id) ?? null;

function renderSource(law: SavedLaw, title: string) {
  if (!isWebLink(law.url)) return nothing;
  return html` <a
      href=${law.url}
      target=${SOURCE_LINK_TARGET}
      title=${law.url}
      aria-label=${`Source of ${title}`}
      ><i class="fa-solid fa-arrow-up-right-from-square" aria-hidden="true"></i
    ></a>`;
}

function renderLink(law: SavedLaw, canEdit: boolean) {
  const title = isWebLink(law.url) ? lawTitle(law) : law.url;
  const name = canEdit
    ? html`<a href=${lawPageUrl(law.id)}>${title}</a>`
    : html`${title}`;
  return html`<span>${name}${renderSource(law, title)}</span>`;
}

function renderLaw(
  law: SavedLaw,
  read: LawRead | null,
  text: Document | null,
  canEdit: boolean,
) {
  const status = lawStatus(read, text);
  return html`${renderLink(law, canEdit)}<span
      class="governing-law__fig ${status.short ? "governing-law__fig--short" : ""}"
      >${status.text}</span
    >`;
}

function renderStateLaw(law: SavedLaw, reads: LawRead[], canEdit: boolean) {
  return html`<div class="governing-law__row">
    <span class="governing-law__label">${LAW_KIND_LABEL[law.kind]}</span>
    <span class="governing-law__law"
      >${renderLaw(law, readOf(reads, law), null, canEdit)}</span
    >
    <span></span>
  </div>`;
}

function renderStateLaws(
  stateCode: string,
  stateLaws: SavedLaw[],
  reads: LawRead[],
  canEdit: boolean,
) {
  if (!stateLaws.length) return nothing;
  return html`<div class="pane__section">
      <a href=${municipalitiesUrl(stateCode)}>${stateLabelForCode(stateCode)}</a
      ><span class="pane__section-right">${stateLaws.length}</span>
    </div>
    ${stateLaws.map((law) => renderStateLaw(law, reads, canEdit))}`;
}

// Saving: the trigger says so and opens nothing until the write settles.
function renderTrigger(slot: LawSlot, saving: boolean) {
  const id = editorId(slot.kind);
  if (saving) {
    return html`<button
      type="button"
      class="pane__title-link jurisdiction-details__edit"
      style=${popupAnchors(id).trigger}
    >
      Saving…
    </button>`;
  }
  return html`<button
    type="button"
    class="pane__title-link jurisdiction-details__edit"
    style=${popupAnchors(id).trigger}
    popovertarget=${id}
    aria-label=${`${slot.law ? "Edit" : "Add"} ${LAW_KIND_LABEL[slot.kind]}`}
  >
    ${slot.law ? "edit" : "add"}
  </button>`;
}

function renderText(slot: LawSlot, text: Document, handlers: LawsHandlers) {
  return renderField(
    "text",
    html`<span class="person-editor__readonly"
      >${textLine(text)}&nbsp;&nbsp;<button
        type="button"
        class="pane__title-link jurisdiction-details__edit"
        popovertarget=${editorId(slot.kind)}
        popovertargetaction="hide"
        aria-label=${`Remove the ${LAW_KIND_LABEL[slot.kind]}'s text`}
        @click=${() => handlers.onRemoveText(slot.kind, text)}
      >
        remove
      </button></span
    >`,
  );
}

function renderRemoveLaw(kind: LawKind, law: SavedLaw, handlers: LawsHandlers) {
  return html`<button
    type="button"
    class="pane__title-link jurisdiction-details__edit"
    popovertarget=${editorId(kind)}
    popovertargetaction="hide"
    aria-label=${`Remove the ${LAW_KIND_LABEL[kind]}`}
    @click=${() => handlers.onRemoveLaw(kind, law)}
  >
    remove
  </button>`;
}

function renderUpload() {
  return html`${renderField("text", html`<input type="file" name=${FILE_FIELD} aria-label="The law's text" />`)}
  ${renderField(
    "got it",
    html`<select name=${OBTAINED_HOW_FIELD} aria-label="How you got it">
      ${OBTAINED_HOWS.map((how) => html`<option value=${how}>${OBTAINED_HOW_LABEL[how]}</option>`)}
    </select>`,
  )}`;
}

// None with no file chosen, or when the law already has its text (no file field then).
// Closed without saving, the popup forgets what was typed; after a save it keeps it, so a refusal can be fixed.
const SAVED = "saved";

function resetUnsaved(e: ToggleEvent) {
  if (e.newState !== "closed") return;
  const form = (e.target as HTMLElement).querySelector(
    "form",
  ) as HTMLFormElement;
  if (form.dataset[SAVED]) {
    delete form.dataset[SAVED];
    return;
  }
  form.reset();
}

function takeUpload(form: HTMLFormElement): Upload | null {
  const fileInput = form.elements.namedItem(
    FILE_FIELD,
  ) as HTMLInputElement | null;
  const file = fileInput?.files?.[0];
  if (!fileInput || !file) return null;
  const how = form.elements.namedItem(OBTAINED_HOW_FIELD) as HTMLSelectElement;
  fileInput.value = "";
  return { file, obtainedHow: how.value as ObtainedHow };
}

// Until the documents load, the popup offers the link only: an upload then could repeat a text already sent.
function renderTextField(
  slot: LawSlot,
  documents: Document[] | null,
  text: Document | null,
  handlers: LawsHandlers,
) {
  if (documents === null) return nothing;
  return text ? renderText(slot, text, handlers) : renderUpload();
}

function renderEditor(
  slot: LawSlot,
  documents: Document[] | null,
  text: Document | null,
  handlers: LawsHandlers,
) {
  // The file is cleared once taken, so a second Save never sends it twice; the link stays as typed if refused.
  const submit = (e: Event) => {
    e.preventDefault();
    const form = e.target as HTMLFormElement;
    const link = form.elements.namedItem(URL_FIELD) as HTMLInputElement;
    const refused = linkError(link.value);
    link.setCustomValidity(refused ?? "");
    if (refused) {
      link.reportValidity();
      return;
    }
    form.dataset[SAVED] = "true";
    (form.closest("[popover]") as HTMLElement).hidePopover();
    handlers.onSave(slot.kind, slot.law, link.value.trim(), takeUpload(form));
  };
  return popup(
    editorId(slot.kind),
    "law-edit",
    html`<form @submit=${submit}>
      <div class="jurisdiction-details__fields">
        ${renderField(
          "link",
          html`<div class="law-edit__link">
            <input
              type="url"
              name=${URL_FIELD}
              required
              placeholder="https://"
              value=${slot.law?.url ?? ""}
              aria-label=${`Link to the ${LAW_KIND_LABEL[slot.kind]}'s table of contents`}
              @input=${(e: Event) => (e.target as HTMLInputElement).setCustomValidity("")}
            />${slot.law ? renderRemoveLaw(slot.kind, slot.law, handlers) : nothing}
          </div>`,
        )}
        ${renderTextField(slot, documents, text, handlers)}
      </div>
      <div class="jurisdiction-details__actions">
        <button class="btn-primary" type="submit">Save</button>
      </div>
    </form>`,
    resetUnsaved,
  );
}

function renderSlot(slot: LawSlot, view: LawsView) {
  const text =
    slot.law && view.documents ? textOf(view.documents, slot.law.id) : null;
  const error = view.errors[slot.kind];
  return html`<div class="governing-law__row">
    <span class="governing-law__label">${LAW_KIND_LABEL[slot.kind]}</span>
    <span class="governing-law__law">
      ${slot.law ? renderLaw(slot.law, readOf(view.reads, slot.law), text, view.canEdit) : html`<span class="governing-law__fig">none</span>`}
      ${error ? html`<span class="governing-law__error" role="alert">${error}</span>` : nothing}
    </span>
    ${view.canEdit ? renderTrigger(slot, view.saving.includes(slot.kind)) : html`<span></span>`}
    ${view.canEdit ? renderEditor(slot, view.documents, text, view.handlers) : nothing}
  </div>`;
}

export function renderLaws(view: LawsView) {
  const slots = lawSlots(view.laws, view.kinds);
  return pane(
    html`<b>laws</b
      ><span class="pane__title-right"
        >${view.stateLaws.length + view.laws.length}</span
      >`,
    null,
    html`<div class="governing-law__rows governing-law__laws">
        ${renderStateLaws(view.stateCode, view.stateLaws, view.reads, view.canEdit)}
        <div class="pane__section">
          ${view.placeName}<span class="pane__section-right"
            >${view.laws.length}</span
          >
        </div>
        ${slots.map((slot) => renderSlot(slot, view))}
      </div>
      ${view.documentsError ? html`<p class="governing-law__error" role="alert">${view.documentsError}</p>` : nothing}`,
    undefined,
    LAWS_ANCHOR,
  );
}
