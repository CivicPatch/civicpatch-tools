import { html, nothing, type TemplateResult } from "lit-html";
import "../person-image.js";
import "./person-card-grid.css";
import {
  type PersonCard,
  personOf,
  cardKey,
  DEPARTING,
} from "./person-cards.js";
import { postName, type RoleOption } from "../posts-list/posts-model.js";
import { type DiffRecord, type FieldSpec } from "../fields/field-model.js";
import { PERSON_LINK_TARGET } from "../../utils/source-links.js";
import {
  DETAIL_FIELDS,
  SOURCES_KEY,
  values,
  renderLink,
  renderSources,
  sourceMapFor,
  type SourceMap,
} from "../review-preview/preview-values.js";
import { groupByRole, roleWithLabel } from "./person-card-grid-model.js";
import { formatDayRange } from "../../utils/day-format.js";

const AVATAR_SIZE = "var(--row-photo)";

// The url scheme a contact field's value needs prepended to become a link — email and phone
// render identically otherwise, so this is the only thing that told them apart.
const CONTACT_SCHEME: Record<string, string> = {
  emails: "mailto:",
  phones: "tel:",
};

const URLS_KEY = "urls";

export interface PersonCardGridOptions {
  onOpenPerson?: ((card: PersonCard) => void) | null;
  openCardKey?: string | null;
  renderEditor?: ((card: PersonCard) => unknown) | null;
  // Matches whatever prefix the caller's own renderEditor gives the inline editor's id, so the
  // card's button can point `aria-controls` at it. No prefix, no `aria-controls` — a caller
  // that never opens an editor (a read-only grid) has nothing to point at.
  idPrefix?: string;
  // Makes each name a link; only a grid whose cards never open passes it.
  personHref?: ((card: PersonCard) => string) | null;
}

export interface CardShellOptions {
  card: PersonCard;
  ariaLabel: string;
  isOpen: boolean;
  onOpenPerson?: ((card: PersonCard) => void) | null;
  editorId?: string;
  // An extra class beyond `rperson`/`rperson--interactive`/`rperson--open` — review's diff
  // status tint (`review-row--${status}`), which plain jurisdiction cards have no equivalent
  // of.
  extraClass?: string;
}

// The one `.rperson`/`.rperson__open` shell, shared by the jurisdiction roster and review's
// diff cards — content (avatar, name, fields, whatever a caller needs) is the only thing that
// differs between them. `.rperson__open` is pointer-events: none (person-card-grid.css) so a
// mouse click reaches the real content underneath instead of the invisible button, which is
// what lets a name or field value be selected/copied. This shell's own click handler is what
// actually opens the editor: it catches that bubbled click (mouse) and the button's own
// synthetic one (Enter/Space, keyboard), but not a drag-to-select (an active selection means
// the click ended a selection, not a click) or a real link's own click (it navigates; this
// must not also open the card).
export function renderCardShell(
  {
    card,
    ariaLabel,
    isOpen,
    onOpenPerson,
    editorId,
    extraClass = "",
  }: CardShellOptions,
  content: unknown,
) {
  const handleCardClick = (e: MouseEvent) => {
    if (!onOpenPerson) return;
    if (window.getSelection()?.toString()) return;
    if ((e.target as HTMLElement)?.closest?.("a")) return;
    onOpenPerson(card);
  };
  return html`
    <li
      class="rperson ${onOpenPerson ? "rperson--interactive" : ""} ${isOpen
        ? "rperson--open"
        : ""} ${extraClass}"
      @click=${handleCardClick}
    >
      ${onOpenPerson
        ? html`<button
            type="button"
            class="rperson__open"
            aria-label=${ariaLabel}
            aria-expanded=${isOpen}
            aria-controls=${editorId || nothing}
          ></button>`
        : nothing}
      ${content}
    </li>
  `;
}

function renderFieldValue(field: FieldSpec, list: string[]) {
  const scheme = CONTACT_SCHEME[field.key];
  if (scheme)
    return list.map(
      (value) => html`<a class="pc-link pc-contact" href="${scheme}${value}">${value}</a>`,
    );
  if (field.key === URLS_KEY)
    return list.map((url) => renderLink(url, url, PERSON_LINK_TARGET, "pc-url"));
  return list.join(", ");
}

function renderFieldRow(field: FieldSpec, list: string[]) {
  return html`<span class="pv">
    <span class="pvk">${field.label.toLowerCase()}</span>
    <span class="pvv">${renderFieldValue(field, list)}</span>
  </span>`;
}

function renderTermRow(record: DiffRecord) {
  const term = formatDayRange(record?.start_date ?? null, record?.end_date ?? null);
  if (term === "") return nothing;
  return html`<span class="pv">
    <span class="pvk">term of office</span>
    <span class="pvv">${term}</span>
  </span>`;
}

// `extraRows` are rows the caller adds after the contact rows.
export function renderFields(record: DiffRecord, sources: SourceMap, extraRows: TemplateResult | typeof nothing) {
  const populated = DETAIL_FIELDS.filter((field) => field.key !== SOURCES_KEY)
    .map((field) => [field, values(record, field)] as const)
    .filter(([, list]) => list.length > 0);
  return html`<span class="pc-vals">
      ${populated.map(([field, list]) => renderFieldRow(field, list))}${extraRows}
    </span>
    <span class="pc-srcs">${renderSources(record, sources)}</span>`;
}

interface Subtitle {
  post: string;
  member: string;
}

// Two lines, not one: `label` used to already include the post's own name (`render
// (MembershipLabel(...))` on the backend composed it seat-first) — now it is only what the
// occupant's own labels said beyond it, so the two render separately rather than glued
// together into a string that repeated the group heading's own role.
function subtitleFor(record: DiffRecord): Subtitle {
  const held = (
    record?.memberships as
      | { role_label: string; post_label: string; label: string | null }[]
      | undefined
  )?.[0];
  return {
    post: held ? roleWithLabel(held.role_label, postName(held)) : "",
    member: held?.label ?? "",
  };
}

function roleOf(record: DiffRecord): string {
  return (record?.memberships as { role_label: string }[] | undefined)?.[0]?.role_label ?? "";
}

function renderPerson(
  card: PersonCard,
  sources: SourceMap,
  { onOpenPerson, openCardKey, idPrefix, personHref }: PersonCardGridOptions,
) {
  const record = personOf(card);
  const name = record?.name || "(unnamed)";
  const { post, member } = subtitleFor(record);
  // By card key, not person id: a person on two bodies has a row in each, and only the one
  // that was clicked opens. The two are the same string for a card with no body.
  const isOpen = onOpenPerson ? cardKey(card) === openCardKey : false;
  const ariaSubtitle = [post && `post ${post}`, member && `member ${member}`]
    .filter(Boolean)
    .join(", ");
  const roles = [roleOf(record), member].filter(Boolean).join(", ");
  const nameBlock = html`<h4 class="pc-name">${personHref ? html`<a href=${personHref(card)}>${name}</a>` : name}</h4>
    ${roles ? html`<span class="pc-sub">${roles}</span>` : nothing}`;
  return renderCardShell(
    {
      card,
      ariaLabel: `${name}${ariaSubtitle ? `, ${ariaSubtitle}` : ""}`,
      isOpen,
      onOpenPerson,
      editorId: idPrefix ? `${idPrefix}${cardKey(card)}` : undefined,
      extraClass: DEPARTING.has(card.status) ? "rperson--removing" : "",
    },
    html`
      <span class="pc-av">
        <person-image
          .person=${record ?? {}}
          .size=${AVATAR_SIZE}
        ></person-image>
      </span>
      <span class="pc-ident">
        <span class="pc-open">${nameBlock}</span>
        ${renderFields(record, sources, renderTermRow(record))}
      </span>
      ${onOpenPerson
        ? html`<i
            class="fa-solid fa-chevron-down pc-hint"
            aria-hidden="true"
          ></i>`
        : nothing}
    `,
  );
}

function renderGroupHead(roleLabel: string, count: number) {
  return html`
    <h3 class="rgrouphead">
      ${roleLabel}${count > 1
        ? html` <span class="sub">${count}</span>`
        : nothing}
    </h3>
  `;
}

// `renderCards` renders the group's people in whatever shape a caller needs (a plain map for the
// jurisdiction grid; runs of folded strips and diff cards for review), each open editor included.
export function renderRoleGroup<T>(
  roleLabel: string,
  items: T[],
  renderCards: (items: T[]) => unknown,
): unknown {
  if (!items.length) return nothing;
  return html`
    <section class="rgroup">
      ${renderGroupHead(roleLabel, items.length)}
      <ul class="rgrid" aria-label="${items.length} people">${renderCards(items)}</ul>
    </section>
  `;
}

// The open person's editor, as the list item right after their row.
export function renderEditorItem(editor: unknown) {
  return html`<li class="rgrid__editor">${editor}</li>`;
}

export function groupCardsByRole(cards: PersonCard[], roles: RoleOption[]) {
  return groupByRole(
    cards.map((card) => ({
      id: card.personId,
      memberships: personOf(card)?.memberships?.map((membership) => ({
        role_id: membership.role_id,
        role_label: membership.role_label,
        post_label: membership.post_label,
        membership_label: membership.label,
      })),
      card,
    })),
    roles.map((role) => role.id),
  );
}

export function renderPersonCardGrid(
  cards: PersonCard[],
  roles: RoleOption[],
  options: PersonCardGridOptions = {},
) {
  const { openCardKey, renderEditor } = options;
  const groups = groupCardsByRole(cards, roles);
  const sources = sourceMapFor(cards.map((card) => personOf(card)));

  return html`<div class="rgroup-list">
    ${groups.map((group) =>
      renderRoleGroup(
        group.roleLabel,
        group.people,
        (people) =>
          people.map(
            ({ card }) => html`${renderPerson(card, sources, options)}${renderEditor &&
              cardKey(card) === openCardKey
                ? renderEditorItem(renderEditor(card))
                : nothing}`,
          ),
      ),
    )}
  </div>`;
}
