import "./config-editor.css";
import { html } from "lit-html";
import { component, useState, useEffect } from "haunted";
import { fetchRoles } from "../../api.js";
import { useAuth } from "../../hooks/useAuth.js";
import "../../components/select-state/select-state.js";

const ALL_LEVELS = "";
const LEVEL_OPTIONS = [
  { value: ALL_LEVELS, label: "All levels" },
  { value: "local", label: "Local" },
  { value: "counties", label: "Counties" },
];

// More than one alias opens in place, as the demo's `.role-aliases`.
function aliasCell(aliases) {
  if (!aliases?.length) return "none";
  if (aliases.length === 1) return aliases[0];
  return html`<details class="config-editor__aliases">
    <summary>${aliases.length} aliases</summary>
    ${aliases.map((alias) => html`<div>${alias}</div>`)}
  </details>`;
}

function TermTable({ terms }) {
  return html`
    <div class="config-editor__table-wrapper">
    <table class="config-editor__table">
      <thead>
        <tr>
          <th>Role</th>
          <th>Unique</th>
          <th>Aliases</th>
        </tr>
      </thead>
      <tbody>
        ${terms.length === 0
          ? html`<tr>
              <td colspan="3" class="config-editor__empty">No roles yet.</td>
            </tr>`
          : terms.map(
              (t) => html`
                <tr>
                  <td>${t.label}</td>
                  <td>${t.is_unique ? "yes" : "no"}</td>
                  <td>${aliasCell(t.aliases)}</td>
                </tr>
              `,
            )}
      </tbody>
    </table>
    </div>
  `;
}

customElements.define(
  "civ-term-table",
  component(TermTable, { useShadowDOM: false }),
);

function ConfigEditor({ filter, anchor }) {
  const { permissions } = useAuth();

  const [terms, setTerms] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [level, setLevel] = useState(ALL_LEVELS);
  const [stateCode, setStateCode] = useState("");

  const load = () => {
    setTerms(null);
    setLoadError(null);
    fetchRoles({ level, state: stateCode })
      .then((r) => setTerms(r.data?.roles || []))
      .catch((e) => setLoadError(e.message));
  };

  useEffect(() => {
    if (permissions.can_write_config) load();
  }, [permissions.can_write_config, level, stateCode]);

  const filtered = (terms ?? []).filter((t) =>
    t.label.toLowerCase().includes(filter.toLowerCase()),
  );

  const loading = terms === null && !loadError;

  const rolesSection = html`
    <h2 class="pane__section" id=${anchor}>
      Roles
      ${terms !== null ? html`<span class="pane__section-right">${terms.length}</span>` : null}
    </h2>
    <div class="config-editor__section-body">
      <div class="config-editor__layer">
        <label>
          Level
          <select
            @change=${(e) => setLevel(e.target.value)}
          >
            ${LEVEL_OPTIONS.map(
              (option) =>
                html`<option value=${option.value} ?selected=${option.value === level}>
                  ${option.label}
                </option>`,
            )}
          </select>
        </label>
        ${level === ALL_LEVELS
          ? null
          : html`<label>
              State
              <civ-select-state
                .selected=${stateCode}
                @state-change=${(e) => setStateCode((e.detail.state || "").toLowerCase())}
              ></civ-select-state>
            </label>`}
      </div>
      ${loadError
        ? html`<p class="config-editor__error">${loadError}</p>`
        : null}
      ${loading ? html`<div>Loading…</div>` : null}
      ${terms !== null
        ? html`
            <civ-term-table .terms=${filtered}></civ-term-table>
          `
        : null}
    </div>
  `;

  return html`<div class="config-editor__inline">
    ${permissions.can_write_config ? rolesSection : null}
  </div>`;
}

customElements.define(
  "issues-config-editor",
  component(ConfigEditor, { useShadowDOM: false }),
);
