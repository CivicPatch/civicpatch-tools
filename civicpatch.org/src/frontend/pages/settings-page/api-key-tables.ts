import { html, type TemplateResult } from "lit-html";
import { INLINE_DETAIL_OWNER, INLINE_DETAIL_SCROLLER } from "../../components/inline-detail/inline-detail.js";

// Mirrors ApiKeyScope in schemas/common.py.
export const AGENT_SCOPE = "agent";
export const FULL_SCOPE = "full";
export type ApiKeyScope = typeof AGENT_SCOPE | typeof FULL_SCOPE;

const SCOPE_NAMES: Record<ApiKeyScope, string> = {
  [AGENT_SCOPE]: "Agent",
  [FULL_SCOPE]: "Full",
};

export type ApiKey = {
  id: number;
  suffix: string;
  created_at: string | null;
  revoked_at: string | null;
  scope: ApiKeyScope;
  label: string | null;
  last_used_at: string | null;
};

export function formatDate(value: string | null): string {
  if (!value) return "never";
  return new Date(value).toLocaleDateString();
}

const ACTIVE_COLUMNS = 6;

// The new key's detail goes under the row with its id, if the list has it.
export type KeyDetail = { key_id: number; detail: TemplateResult };

export function renderActiveKeys(
  keys: ApiKey[],
  revokingId: number | null,
  onRevoke: (id: number) => void,
  keyDetail: KeyDetail | null,
) {
  if (!keys.length) return html`<p class="api-keys__hint">No keys yet.</p>`;
  return html`
    <div class="api-keys__scroll ${INLINE_DETAIL_SCROLLER}">
      <table class="api-keys__table">
        <thead>
          <tr>
            <th>For</th>
            <th>Key</th>
            <th>Access</th>
            <th>Created</th>
            <th>Last used</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          ${keys.map(
            (key) => html`
              <tr class=${keyDetail?.key_id === key.id ? INLINE_DETAIL_OWNER : ""}>
                <td>${key.label ?? ""}</td>
                <td class="api-key__suffix">…${key.suffix}</td>
                <td>${SCOPE_NAMES[key.scope]}</td>
                <td>${formatDate(key.created_at)}</td>
                <td>${formatDate(key.last_used_at)}</td>
                <td class="api-key__actions">
                  <button
                    type="button"
                    class="civ-action-btn"
                    ?disabled=${revokingId === key.id}
                    @click=${() => onRevoke(key.id)}
                  >
                    Revoke
                  </button>
                </td>
              </tr>
              ${keyDetail?.key_id === key.id
                ? html`<tr><td colspan=${ACTIVE_COLUMNS}>${keyDetail.detail}</td></tr>`
                : null}
            `,
          )}
        </tbody>
      </table>
    </div>
  `;
}

export function renderRevokedKeys(keys: ApiKey[]) {
  if (!keys.length) return null;
  return html`
    <h2 class="pane__section">
      revoked keys <span class="pane__section-right">${keys.length}</span>
    </h2>
    <div class="api-keys__scroll">
        <table class="api-keys__table">
          <thead>
            <tr>
              <th>For</th>
              <th>Key</th>
              <th>Access</th>
              <th>Created</th>
              <th>Last used</th>
              <th>Revoked</th>
            </tr>
          </thead>
          <tbody>
            ${keys.map(
              (key) => html`
                <tr>
                  <td>${key.label ?? ""}</td>
                  <td class="api-key__suffix">…${key.suffix}</td>
                  <td>${SCOPE_NAMES[key.scope]}</td>
                  <td>${formatDate(key.created_at)}</td>
                  <td>${formatDate(key.last_used_at)}</td>
                  <td>${formatDate(key.revoked_at)}</td>
                </tr>
              `,
            )}
          </tbody>
        </table>
    </div>
  `;
}
