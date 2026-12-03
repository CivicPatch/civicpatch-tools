import { html, nothing } from "lit-html";
import "../../components/action-btn/action-btn.css";
import { renderInlineDetail } from "../../components/inline-detail/inline-detail.js";
import { renderActiveKeys, renderRevokedKeys } from "./api-key-tables.js";
import { renderKeyForm, renderNewKey, type Copier } from "./setup-view.js";
import type { ApiKeysState } from "./use-api-keys.js";

// The create response has no id; the stored suffix is the key's last four characters.
const KEY_SUFFIX_LENGTH = 4;

export type RevokedToggle = {
  shown: boolean;
  onToggle: () => void;
};

/** The keys view: the active keys (the new one first, its secret under it), a form, then revoked. */
export function renderKeysView(keys: ApiKeysState, copier: Copier, revoked: RevokedToggle) {
  const created = keys.created;
  const createdRow = created
    ? keys.keys.find((key) => !key.revoked_at && key.suffix === created.api_key.slice(-KEY_SUFFIX_LENGTH)) ?? null
    : null;
  const activeKeys = keys.keys
    .filter((key) => !key.revoked_at)
    .sort((a, b) => Number(b === createdRow) - Number(a === createdRow));
  const revokedKeys = keys.keys.filter((key) => key.revoked_at);
  const createdDetail = created
    ? renderInlineDetail("New key", "done", keys.dismissCreated, renderNewKey(created.api_key, copier))
    : null;

  return html`
    <div class="pane__title"><b>API keys</b><span>${activeKeys.length} active</span></div>
    ${createdRow ? nothing : createdDetail}
    ${renderActiveKeys(
      activeKeys,
      keys.revokingId,
      keys.revoke,
      createdRow && createdDetail ? { key_id: createdRow.id, detail: createdDetail } : null,
    )}
    <p class="connect-hint">New key:</p>
    ${renderKeyForm(keys)}
    ${revokedKeys.length
      ? html`<button type="button" class="connect-field__copy" @click=${revoked.onToggle}>
          ${revoked.shown ? "hide" : "show"} ${revokedKeys.length} revoked
        </button>`
      : nothing}
    ${revoked.shown ? renderRevokedKeys(revokedKeys) : nothing}
  `;
}
