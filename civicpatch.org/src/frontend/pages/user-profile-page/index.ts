// A light, admin-only view of one user: who they are, their last few changesets, and the way into
// their activity, where rollback lives.

import { html } from "lit-html";
import { component, useState, useEffect } from "haunted";
import { fetchAdminUser, fetchRollbackCandidates } from "../../api.js";
import {
  type AdminUser,
  type RollbackCandidate,
  changesetKindLabel,
  userLabel,
} from "./shared.js";
import { jurisdictionOcdidToPath } from "../../components/ocdid-utils.js";
import { SectionNav, userSection } from "../../components/section-nav/index.js";
import "../../components/panel/panel.css";
import "./user-profile-page.css";
import { formatDateTime } from "../../utils/date-utils.js";

const RECENT_SHOWN = 5;

interface UserProfilePageProps {
  target_user_id: string;
  username: string;
}

function UserProfilePage({ target_user_id, username }: UserProfilePageProps) {
  const [user, setUser] = useState<AdminUser | null>(null);
  const [userLoadError, setUserLoadError] = useState<string | null>(null);
  const [changesets, setChangesets] = useState<RollbackCandidate[] | null>(null);

  useEffect(() => {
    if (!target_user_id) return;
    fetchAdminUser(target_user_id)
      .then((result: { data: AdminUser }) => setUser(result.data))
      .catch((err: Error) => setUserLoadError(err.message));
    fetchRollbackCandidates(target_user_id)
      .then((result: { data: RollbackCandidate[] }) => setChangesets(result.data))
      .catch(() => setChangesets([]));
  }, [target_user_id]);

  const label = userLabel(user, username);

  const profilePath = `/~${username}`;

  return html`
    <main class="user-profile-page page-content" data-layout="mux">
      <div class="sectioned">
        ${SectionNav("user", userSection(username, changesets?.length ?? null), profilePath)}
        <div class="secbody">
          <div class="user-profile-page__header">
            <h1 class="user-profile-page__title">${label}</h1>
            ${user
              ? html`
                  <dl class="user-profile-page__meta">
                    <dt>Role</dt>
                    <dd>${user.role}</dd>
                    <dt>Provider</dt>
                    <dd>${user.provider}</dd>
                    <dt>Last login</dt>
                    <dd>
                      ${user.last_login_at
                        ? formatDateTime(user.last_login_at)
                        : "—"}
                    </dd>
                  </dl>
                `
              : null}
            ${userLoadError
              ? html`<p class="user-profile-page__error">${userLoadError}</p>`
              : null}
          </div>

          <h2 class="pane__section">recent</h2>
          ${changesets === null
            ? html`<p class="user-profile-page__status">Loading…</p>`
            : changesets.length === 0
              ? html`<p class="user-profile-page__status">No history yet.</p>`
              : html`<table class="user-profile-page__recent" aria-label="recent changesets">
                  <tbody>
                    ${changesets.slice(0, RECENT_SHOWN).map(
                      (changeset) => html`<tr>
                        <td>${changesetKindLabel(changeset.kind)}</td>
                        <td>
                          <a href="/${jurisdictionOcdidToPath(changeset.jurisdiction_ocdid)}"
                            >${changeset.jurisdiction_name}</a
                          >
                        </td>
                        <td class="user-profile-page__when">${formatDateTime(changeset.published_at)}</td>
                      </tr>`,
                    )}
                  </tbody>
                </table>`}
          <div class="user-profile-page__actions">
            <a class="btn" href="${profilePath}/activity">view activity and roll back</a>
            <span class="user-profile-page__status">every changeset this account published, with rollback</span>
          </div>
        </div>
      </div>
    </main>
  `;
}

customElements.define(
  "user-profile-page",
  component(UserProfilePage as any, {
    useShadowDOM: false,
    observedAttributes: ["target_user_id", "username"],
  }),
);
export default UserProfilePage;
