import "./posts-list.css";
import { html } from "lit-html";
import { inputValue } from "../fields/field-controls.js";
import { component, useState } from "haunted";
import { createPost } from "../../api.js";
import {
  ADDABLE_DIVISIONS,
  AT_LARGE_DIVISION,
  buildDivisionOcdid,
  derivedPostLabel,
  divisionName,
  divisionSelection,
} from "./posts-model.js";
import type { AddableDivision, RoleOption } from "./posts-model.js";
import { isDivisionValue } from "../../utils/division-utils.js";
import { hostDispatch } from "../../utils/host-dispatch.js";
import { renderSegmented } from "../segmented/segmented.js";
import "../picker/picker.js";
import { type PickDetail } from "../picker/picker.js";

type PostFormHost = HTMLElement & {
  jurisdictionOcdid?: string;
  organizationId?: string;
  roles?: RoleOption[];
  // Pre-fill only — every field stays editable, so a caller (civ-office-picker) that already
  // knows the role/division someone picked does not make them re-enter it, but changing it
  // here is a normal revision, not a mismatch with wherever the pick came from. A division
  // ocdid, not the {divisionKind, divisionValue} pair this form itself splits it into — that
  // split is this form's own internal representation, not something a caller should have to
  // know.
  initialRoleId?: string;
  initialDivisionOcdid?: string;
};

export const ADDED_EVENT = "added";
export const CANCEL_EVENT = "cancel";

// Unpicked. A role has to be chosen rather than defaulted, because every default is a real
// role and filing a post under the wrong one is invisible once saved.
const NO_ROLE = "";

const byLabel = (a: RoleOption, b: RoleOption) => a.label.localeCompare(b.label);

function PostForm(host: PostFormHost) {
  const initialDivision = divisionSelection(host.initialDivisionOcdid ?? "");
  const [roleId, setRoleId] = useState(host.initialRoleId ?? NO_ROLE);
  const [divisionKind, setDivisionKind] = useState<AddableDivision>(initialDivision.divisionKind);
  const [divisionValue, setDivisionValue] = useState(initialDivision.divisionValue);
  const [label, setLabel] = useState("");
  // Until someone types, the field tracks role and division rather than sitting empty —
  // so the name the post will get is visible before saving, not after.
  const [labelTouched, setLabelTouched] = useState(false);
  const [headcount, setHeadcount] = useState("1");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleCancel = () => hostDispatch(host, CANCEL_EVENT);
  const handleRole = (e: CustomEvent<PickDetail>) => setRoleId(e.detail.value);
  // Whitespace stripped as typed: a division value is a single token, and pasting
  // "Ward 3" should land as "3" rather than failing validation for a reason the field
  // never showed.
  const handleDivisionValue = (e: Event) =>
    setDivisionValue(inputValue(e).replace(/\s+/g, ""));
  const handleLabel = (e: Event) => {
    setLabelTouched(true);
    setLabel(inputValue(e));
  };
  const handleHeadcount = (e: Event) => setHeadcount(inputValue(e));

  const needsValue = divisionKind !== AT_LARGE_DIVISION;
  const jurisdiction = host.jurisdictionOcdid ?? "";
  const divisionOcdid = jurisdiction
    ? buildDivisionOcdid(jurisdiction, divisionKind, divisionValue)
    : "";
  const roleLabel = [...(host.roles ?? [])].find((role) => role.id === roleId)?.label ?? "";
  // Shown, not stored: the field tracks the pickers until someone overrides it, and an
  // untouched field saves exactly what the server would have derived anyway.
  const labelValue = labelTouched ? label : derivedPostLabel(roleLabel, divisionOcdid);
  // The same closed set the parser accepts. A value outside it builds an ocdid no scrape
  // can ever produce, so the post would sit unmatched forever beside the real one.
  const validValue = !needsValue || isDivisionValue(divisionValue);
  const roles = [...(host.roles ?? [])].sort(byLabel);

  const handleSave = async () => {
    if (!host.jurisdictionOcdid || !host.organizationId || roleId === NO_ROLE || !validValue)
      return;
    setSaving(true);
    setError(null);
    try {
      const division_ocdid = buildDivisionOcdid(
        host.jurisdictionOcdid,
        divisionKind,
        divisionValue,
      );
      const created = await createPost(host.organizationId, {
        role_id: roleId,
        division_ocdid,
        label: labelValue.trim() || null,
        meta_headcount: Number(headcount),
      });
      hostDispatch(host, ADDED_EVENT, {
        post_id: created?.data?.id,
        role_id: roleId,
        division_ocdid,
        label: labelValue.trim() || null,
      });
    } catch (cause) {
      // 409 included: the triple is already taken, and the answer is to raise that post's
      // headcount rather than make a second one.
      setError(String(cause).replace(/^Error:\s*/, ""));
      setSaving(false);
    }
  };

  const fields = html`
    <div class="post-edit">
      <div class="post-edit__field">
        <span class="post-edit__label">Role</span>
        <civ-picker
          .name=${"Role"}
          .noun=${"roles"}
          .options=${roles.map((role) => ({ value: role.id, label: role.label }))}
          .value=${roleId}
          .placeholder=${"Choose a role…"}
          @pick=${handleRole}
        ></civ-picker>
      </div>
      <div class="post-edit__field">
        <span class="post-edit__label">Division</span>
        <span class="post-edit__division">
          ${renderSegmented<AddableDivision>(
            "Division",
            ADDABLE_DIVISIONS.map((option) => ({
              value: option,
              label: option === AT_LARGE_DIVISION ? divisionName("") : option.replace(/_/g, " "),
            })),
            divisionKind,
            setDivisionKind,
          )}
          ${needsValue
            ? html`<input
                type="text"
                class="post-edit__division-value"
                placeholder="3, North, A"
                aria-label="Division number or name"
                .value=${divisionValue}
                @input=${handleDivisionValue}
              />`
            : ""}
        </span>
      </div>
      ${needsValue && divisionValue && !validValue
        ? html`<p class="post-edit__hint post-edit__hint--error">
            A ward or district is numbered, named for a direction (North, Southeast), or a
            single letter — anything else builds an id no scrape will match.
          </p>`
        : ""}
      <label class="post-edit__field">
        <span class="post-edit__label">Label (optional)</span>
        <input
          type="text"
          .value=${labelValue}
          placeholder="Position 8"
          @input=${handleLabel}
        />
      </label>
      <label class="post-edit__field">
        <span class="post-edit__label">Headcount</span>
        <input type="number" min="1" .value=${headcount} @input=${handleHeadcount} />
      </label>
      ${error ? html`<p class="posts-list__error">${error}</p>` : ""}
    </div>
  `;

  return html`
    ${fields}
    <div class="post-edit__actions">
      <button class="btn btn-sm secondary" @click=${handleCancel}>Cancel</button>
      <button
        class="btn btn-sm"
        ?disabled=${saving || !host.organizationId || roleId === NO_ROLE || (needsValue && !validValue)}
        @click=${handleSave}
      >
        ${saving ? "Adding…" : "Add"}
      </button>
    </div>
  `;
}

customElements.define("civ-post-form", component(PostForm, { useShadowDOM: false }));
