import { html } from "lit-html";
import { component, useState, useEffect } from "haunted";
import { fetchAdminUsers, setUserRole } from "../../api.js";
import { useAuth } from "../../hooks/useAuth.js";
import { useToast } from "../../hooks/use-toast.js";
import { PageLinks, adminSection } from "../../components/section-nav/index.js";
import {
  DEFAULT_ROLE,
  ROLES_META,
  getRoleMeta,
  roleRank,
  type RoleKey,
} from "./roles-meta.js";
import type { ConfirmRoleContext } from "./confirm-role-modal.js";
import { renderSegmented } from "../../components/segmented/segmented.js";
import "../../components/status-toast/status-toast.js";
import "../../components/status-toast/status-toast.css";
import "./confirm-role-modal.js";
import "./admin-page.css";
import { formatDateTime } from "../../utils/date-utils.js";
import { openRowLink } from "../../utils/row-link.js";
import { SYSTEM_PROVIDER } from "../../schemas/users.js";


type AdminUser = {
  id: string;
  email: string | null;
  username: string | null;
  provider: string;
  provider_user_id: string;
  role: string;
  last_login_at: string | null;
};

const NO_VALUE = "none";

const isSystem = (user: AdminUser) => user.provider === SYSTEM_PROVIDER;

// Picking the role someone already has takes it away, back to default.
function computeTargetRole(picked: RoleKey, currentRole: string): string {
  return picked === currentRole ? DEFAULT_ROLE : picked;
}

const roleOptions = () => ROLES_META.map((meta) => ({ value: meta.key, label: meta.label }));

// Your own role is changed from the command line, and the system account holds none.
function renderRole(user: AdminUser, isSelf: boolean, onPick: (picked: RoleKey) => void) {
  if (isSystem(user)) return html`<span class="admin-users-table__muted">no role</span>`;
  if (isSelf) return html`${(getRoleMeta(user.role)?.label ?? DEFAULT_ROLE).toLowerCase()}`;
  return renderSegmented<RoleKey>(
    `Role of ${user.username ?? user.email ?? "user"}`,
    roleOptions(),
    getRoleMeta(user.role)?.key,
    onPick,
  );
}

function changedMessage(
  user: AdminUser,
  fromRole: string,
  toRole: string,
): string {
  const who = user.email ?? user.username ?? "user";
  const fromLabel = getRoleMeta(fromRole)?.label ?? "default";
  const toLabel = getRoleMeta(toRole)?.label ?? "default";
  if (roleRank(toRole) > roleRank(fromRole)) {
    return `Promoted ${who} to ${toLabel}`;
  }
  return `Demoted ${who} from ${fromLabel} to ${toLabel}`;
}

function AdminPage() {
  const { user: currentUser, permissions } = useAuth();
  const currentUserId: string | null = currentUser?.user_id ?? null;

  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const { toast, showSuccess, dismissToast } = useToast();

  const [pendingConfirm, setPendingConfirm] =
    useState<ConfirmRoleContext | null>(null);

  useEffect(() => {
    setLoading(true);
    setLoadError(null);
    fetchAdminUsers()
      .then((result: { data: AdminUser[] }) => setUsers(result.data))
      .catch((err: Error) => setLoadError(err.message))
      .finally(() => setLoading(false));
  }, []);

  // Persist the new role and update the local row on success.
  const commitRole = async (
    user: AdminUser,
    fromRole: string,
    toRole: string,
  ): Promise<boolean> => {
    try {
      await setUserRole(user.id, toRole);
      setUsers((prev) =>
        prev.map((u) => (u.id === user.id ? { ...u, role: toRole } : u)),
      );
      showSuccess(changedMessage(user, fromRole, toRole));
      return true;
    } catch (err) {
      const message = err instanceof Error ? err.message : "Unknown error";
      setLoadError(message);
      return false;
    }
  };

  const handleRolePick = (user: AdminUser, picked: RoleKey) =>
    setPendingConfirm({
      userId: user.id,
      userLabel: user.email ?? user.username ?? "user",
      fromRole: user.role,
      toRole: computeTargetRole(picked, user.role),
    });

  const handleConfirmCancel = () => setPendingConfirm(null);

  const handleConfirmRoleConfirmed = async (ev: CustomEvent) => {
    const ctx = ev.detail as ConfirmRoleContext;
    setPendingConfirm(null);
    const user = users.find((u) => u.id === ctx.userId);
    if (!user) return;
    await commitRole(user, ctx.fromRole, ctx.toRole);
  };

  return html`
    <main class="admin-page page-content" data-layout="mux">
      ${PageLinks("admin", adminSection(permissions), "/admin/users")}
      <div class="sectioned">
      <div class="secbody">
      <div class="page-head">
        <h1 class="page-head__title">Users</h1>
        <span class="page-head__desc">${users.length} ${users.length === 1 ? "person" : "people"}</span>
      </div>
      ${loading ? html`<p class="admin-page__status">Loading…</p>` : null}
      ${loadError
        ? html`<p class="admin-page__status admin-page__error">${loadError}</p>`
        : null}
      ${!loading && !loadError && users.length === 0
        ? html`<p class="admin-page__status">No users.</p>`
        : null}
      ${!loading && !loadError && users.length > 0
        ? html`
            <div class="admin-table-scroll">
              <table class="admin-users-table">
                <thead>
                  <tr>
                    <th>user</th>
                    <th>email</th>
                    <th>last sign-in</th>
                    <th>role</th>
                  </tr>
                </thead>
                <tbody>
                  ${users.map((user) => {
                    const isSelf =
                      currentUserId !== null && user.id === currentUserId;
                    return html`
                      <tr
                        class="row-link${isSelf ? " admin-users-table__row--self" : ""}"
                        @click=${openRowLink}
                      >
                        <td>
                          ${user.username
                            ? html`<a href="/~${user.username}" data-row-link>${user.username}</a>`
                            : NO_VALUE}
                          ${isSelf
                            ? html`<span class="admin-users-table__self-tag">you</span>`
                            : null}
                          ${isSystem(user)
                            ? html`<span class="admin-users-table__self-tag">system</span>`
                            : null}
                        </td>
                        <td>${user.email ?? NO_VALUE}</td>
                        <td>
                          ${user.last_login_at
                            ? formatDateTime(user.last_login_at)
                            : NO_VALUE}
                        </td>
                        <td>
                          ${renderRole(user, isSelf, (picked) => handleRolePick(user, picked))}
                        </td>
                      </tr>
                    `;
                  })}
                </tbody>
              </table>
            </div>
            <p class="admin-page__footnote">
              Pick a role to grant it. Pick it again to remove it. Your own role:
              <code>mise run grant_role</code>.
            </p>
          `
        : null}
      ${toast
        ? html`
            <status-toast
              .toast=${toast}
              .onDismiss=${dismissToast}
            ></status-toast>
          `
        : null}
      ${pendingConfirm
        ? html`
            <confirm-role-modal
              .context=${pendingConfirm}
              @modal-close=${handleConfirmCancel}
              @role-confirmed=${handleConfirmRoleConfirmed}
            ></confirm-role-modal>
          `
        : null}
      </div>
      </div>
    </main>
  `;
}

customElements.define(
  "admin-page",
  component(AdminPage, { useShadowDOM: false }),
);
export default AdminPage;
