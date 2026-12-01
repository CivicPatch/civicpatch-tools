import { html } from "lit-html";
import "./merge-confirm.css";
import { cameFromCandidate, mergePreview, type MergePreviewRow } from "./merge-model.js";
import { personOf, type PersonCard } from "../people/person-cards.js";
import { POST_FIELD } from "../fields/field-schema.js";
import { isImage, isMulti, type PresentRecord } from "../fields/field-model.js";
import { postLabelFor, type Post } from "../posts-list/posts-model.js";
import "../person-image.js";

export interface MergeConfirmProps {
  anchor: PersonCard;
  survivor: PersonCard;
  absorbed: PersonCard;
  merged: PresentRecord;
  posts: Post[];
  onBack: () => void;
}

const NONE = html`<span class="merge-confirm__none">none</span>`;

const asItems = (row: MergePreviewRow, value: unknown): string[] => {
  if (isMulti(row.field)) return Array.isArray(value) ? value.filter(Boolean).map(String) : [];
  const text = String(value ?? "").trim();
  return text ? [text] : [];
};

function renderCell(row: MergePreviewRow, value: unknown, posts: Post[], marked: string[] = []) {
  const items = asItems(row, value);
  if (!items.length) return NONE;
  if (isImage(row.field)) {
    return html`<person-image .person=${{ image: items[0] }} .size=${"2.25rem"}></person-image>`;
  }
  return items.map(
    (item) => html`<div class="merge-confirm__value ${marked.includes(item) ? "merge-confirm__value--in" : ""}">
      ${row.field.key === POST_FIELD ? postLabelFor(item, posts) || item : item}
    </div>`,
  );
}

const renderWho = (card: PersonCard, note = "") => {
  const record = personOf(card);
  return html`<span class="merge-confirm__who">
    <person-image .person=${record} .size=${"2.25rem"}></person-image>
    <span>
      <b>${record?.name || "(unnamed)"}</b>
      ${note ? html`<span class="merge-confirm__note">${note}</span>` : ""}
    </span>
  </span>`;
};

export function renderMergeConfirm(props: MergeConfirmProps) {
  const { anchor, survivor, absorbed, merged, posts, onBack } = props;
  const survivorName = personOf(survivor)?.name || "this record";
  const absorbedName = personOf(absorbed)?.name || "the other record";
  const anchorName = personOf(anchor)?.name || "the person";
  const rows = mergePreview(survivor, absorbed, merged);
  return html`
    <div class="merge-confirm">
      <button class="merge-confirm__back" @click=${onBack}>
        <i class="fa-solid fa-arrow-left" aria-hidden="true"></i>
        Back to ${anchorName}
      </button>
      <h2 class="merge-confirm__title">Merge ${survivorName} and ${absorbedName}?</h2>
      <p class="merge-confirm__lede">
        They are the same person. ${survivorName} keeps their record and ${absorbedName} is dropped
        from the list. Lists are combined, and ${absorbedName}'s name is kept as another name so the
        next scrape matches it.
        <span class="merge-confirm__in-key">+ marks what comes from ${absorbedName}.</span>
      </p>
      <div class="merge-confirm__scroll">
        <table class="merge-confirm__grid">
          <caption class="visually-hidden">Merge preview</caption>
          <thead>
            <tr>
              <th scope="col"><span class="visually-hidden">Field</span></th>
              <th scope="col">${renderWho(survivor)}</th>
              <td class="merge-confirm__op" aria-hidden="true">+</td>
              <th scope="col">${renderWho(absorbed)}</th>
              <td class="merge-confirm__op" aria-hidden="true">→</td>
              <th scope="col" class="merge-confirm__result">${renderWho(survivor, "after merging")}</th>
            </tr>
          </thead>
          <tbody>
            ${rows.map(
              (row) => html`<tr>
                <th scope="row" class="merge-confirm__label">${row.field.label}</th>
                <td>${renderCell(row, row.survivorValue, posts)}</td>
                <td class="merge-confirm__op" aria-hidden="true"></td>
                <td>${renderCell(row, row.candidateValue, posts)}</td>
                <td class="merge-confirm__op" aria-hidden="true"></td>
                <td class="merge-confirm__result">
                  ${renderCell(row, row.mergedValue, posts, cameFromCandidate(row))}
                </td>
              </tr>`,
            )}
          </tbody>
        </table>
      </div>
      <p class="merge-confirm__after">
        Anything wrong in the result can be changed in the editor, which opens after merging.
      </p>
    </div>
  `;
}
