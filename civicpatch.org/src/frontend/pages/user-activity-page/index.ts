// The candidate list the profile page's activity widget links into: the user's published
// changesets from the last week, one flat list, no jurisdiction picker.
//
// One row is one changeset, the rollback unit since 2026-09-24. It used to be one claim per row,
// which meant a single roster edit appeared as several independently-undoable rows even though
// nothing could undo half of it.

import { html } from "lit-html";
import { component, useState, useEffect } from "haunted";
import { ref } from "lit/directives/ref.js";
import { usePagerRef } from "../../hooks/use-pager-ref.js";
import { useToast } from "../../hooks/use-toast.js";
import {
  fetchAdminUser,
  fetchRollbackCandidates,
  rollbackUserChangesets,
} from "../../api.js";
import {
  type AdminUser,
  type RollbackCandidate,
  CHANGESET_KIND_ROLLBACK,
  changesetKindLabel,
  userLabel,
} from "../user-profile-page/shared.js";
import { SectionNav, userSection } from "../../components/section-nav/index.js";
import { Pagination } from "../../components/pagination/index.js";
import {
  jurisdictionOcdidToFriendly,
  jurisdictionOcdidToPath,
} from "../../components/ocdid-utils.js";
import "../../components/status-toast/status-toast.js";
import "../../components/status-toast/status-toast.css";
import "../user-profile-page/user-profile-page.css";
// Reused, not copied — the real activity feed's row is the visual reference, so this can
// never drift from what `/activity` itself renders.
import "./confirm-rollback-modal.js";
import "../../components/panel/panel.css";
import "./user-activity-page.css";
import { formatDateTime } from "../../utils/date-utils.js";

const PER_PAGE = 20;

interface UserActivityPageProps {
  target_user_id: string;
  username: string;
}

function UserActivityPage({ target_user_id, username }: UserActivityPageProps) {
  const [user, setUser] = useState<AdminUser | null>(null);

  const [candidates, setCandidates] = useState<RollbackCandidate[]>([]);
  const [candidatesLoading, setCandidatesLoading] = useState(true);
  const [candidatesLoadError, setCandidatesLoadError] = useState<string | null>(null);
  const [page, setPage] = useState(1);

  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [comment, setComment] = useState("");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const { toast, showSuccess, showError, dismissToast } = useToast();
  const { listRef, scrollToTop } = usePagerRef<HTMLElement>();

  useEffect(() => {
    if (!target_user_id) return;
    fetchAdminUser(target_user_id).then((result: { data: AdminUser }) => setUser(result.data));
  }, [target_user_id]);

  const refreshCandidates = () => {
    setCandidatesLoading(true);
    setCandidatesLoadError(null);
    fetchRollbackCandidates(target_user_id)
      .then((result: { data: RollbackCandidate[] }) => {
        setCandidates(result.data);
        setSelected(new Set());
        setPage(1);
      })
      .catch((err: Error) => setCandidatesLoadError(err.message))
      .finally(() => setCandidatesLoading(false));
  };

  useEffect(() => {
    if (!target_user_id) return;
    refreshCandidates();
  }, [target_user_id]);

  const toggleOne = (changesetId: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(changesetId)) next.delete(changesetId);
      else next.add(changesetId);
      return next;
    });
  };

  const totalPages = Math.max(1, Math.ceil(candidates.length / PER_PAGE));
  const pageCandidates = candidates.slice((page - 1) * PER_PAGE, page * PER_PAGE);
  // A rollback is pickable on its own — undoing an undo is rolling it back — but never swept
  // by "select all", which would otherwise alternate between doing and undoing.
  const pageSweepableIds = pageCandidates
    .filter((c) => c.kind !== CHANGESET_KIND_ROLLBACK)
    .map((c) => c.changeset_id);

  // "Select all" is scoped to this page's visible rows, not the whole history — a second
  // page's items are selected by turning to that page, same as checking each box by hand.
  const allSelected =
    pageSweepableIds.length > 0 && pageSweepableIds.every((id) => selected.has(id));
  const toggleAll = () => {
    setSelected((prev) => {
      const next = new Set(prev);
      pageSweepableIds.forEach((id) => (allSelected ? next.delete(id) : next.add(id)));
      return next;
    });
  };

  const label = userLabel(user, username);

  // Built once so Next/Previous re-orients to the top of the list either way — clicking
  // the bottom pager most often leaves the reader below what just changed above them.
  const pager = Pagination({
    page,
    totalPages,
    onPrevious: () => {
      setPage(page - 1);
      scrollToTop();
    },
    onNext: () => {
      setPage(page + 1);
      scrollToTop();
    },
  });

  // The comment is required: a rollback holds only withdraws, so nothing else records why.
  const handleRollbackClick = () => {
    if (selected.size === 0 || comment.trim() === "") return;
    setConfirmOpen(true);
  };

  const handleConfirmCancel = () => {
    if (submitting) return;
    setConfirmOpen(false);
  };

  const handleConfirmed = async () => {
    setSubmitting(true);
    try {
      const result = await rollbackUserChangesets(
        target_user_id,
        Array.from(selected),
        comment,
      );
      const withdrawn = result.data.withdrawn as number;
      showSuccess(`Rolled back ${withdrawn} fact${withdrawn === 1 ? "" : "s"} for ${label}`);
      setComment("");
      setConfirmOpen(false);
      refreshCandidates();
    } catch (err) {
      const message = err instanceof Error ? err.message : "Unknown error";
      showError(`Rollback failed: ${message}`);
      setConfirmOpen(false);
    } finally {
      setSubmitting(false);
    }
  };

  return html`
    <main class="user-profile-page page-content" data-layout="mux">
      <div class="sectioned">
        ${SectionNav(
          "user",
          userSection(username, candidatesLoading ? null : candidates.length),
          `/~${username}/activity`,
        )}
        <div class="secbody">
          <div class="page-head">
            <h1 class="page-head__title">${label} activity</h1>
            ${candidatesLoading || candidatesLoadError
              ? null
              : html`<span class="page-head__desc"
                  >${candidates.length} ${candidates.length === 1 ? "changeset" : "changesets"}
                  published, newest first</span
                >`}
          </div>

          ${candidatesLoading ? html`<p class="user-profile-page__status">Loading…</p>` : null}
          ${candidatesLoadError
            ? html`<p class="user-profile-page__status user-profile-page__error">
                ${candidatesLoadError}
              </p>`
            : null}
          ${!candidatesLoading && !candidatesLoadError && candidates.length === 0
            ? html`<p class="user-profile-page__status">No activity yet.</p>`
            : null}
          ${!candidatesLoading && !candidatesLoadError && candidates.length > 0
            ? html`
                <h2 class="pane__section">
                  changesets <span class="pane__section-right">${candidates.length}</span>
                </h2>
                <label class="candidate-row-list__select-all">
                  <input
                    type="checkbox"
                    .checked=${allSelected}
                    ?disabled=${pageSweepableIds.length === 0}
                    @change=${toggleAll}
                  />
                  Select all (${pageSweepableIds.length})
                </label>
                <table class="user-activity__table" aria-label="user activity" ${ref(listRef)}>
                  <thead>
                    <tr>
                      <th><span class="visually-hidden">select</span></th>
                      <th>kind</th>
                      <th>jurisdiction</th>
                      <th>comment</th>
                      <th>published</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${pageCandidates.map(
                      (candidate) => html`<tr
                        class=${candidate.kind === CHANGESET_KIND_ROLLBACK
                          ? "user-activity__row--rollback"
                          : ""}
                      >
                        <td>
                          <input
                            type="checkbox"
                            aria-label=${`Select ${changesetKindLabel(candidate.kind)} in ${jurisdictionOcdidToFriendly(candidate.jurisdiction_ocdid)}`}
                            .checked=${selected.has(candidate.changeset_id)}
                            @change=${() => toggleOne(candidate.changeset_id)}
                          />
                        </td>
                        <td>${changesetKindLabel(candidate.kind)}</td>
                        <td>
                          <a
                            href="/${jurisdictionOcdidToPath(candidate.jurisdiction_ocdid)}"
                            target="_blank"
                            rel="noopener"
                            >${jurisdictionOcdidToFriendly(candidate.jurisdiction_ocdid)}</a
                          >
                        </td>
                        <td>${candidate.comment ?? html`<span class="user-activity__none">none</span>`}</td>
                        <td class="user-activity__when">${formatDateTime(candidate.published_at)}</td>
                      </tr>`,
                    )}
                  </tbody>
                </table>
                ${pager}

                <h2 class="pane__section">roll back</h2>
                <label class="candidate-list__reason-label" for="user-activity-comment">reason</label>
                <textarea
                  id="user-activity-comment"
                  class="candidate-list__reason-input"
                  rows="2"
                  required
                  placeholder="Why is this being rolled back?"
                  .value=${comment}
                  @input=${(e: Event) => setComment((e.target as HTMLTextAreaElement).value)}
                ></textarea>
                <button
                  class="btn btn-sm destructive user-profile-page__rollback-button"
                  @click=${handleRollbackClick}
                  ?disabled=${selected.size === 0 || comment.trim() === ""}
                >
                  Roll back ${selected.size} selected
                </button>
                <p class="user-activity__note">
                  Rolling back a changeset reverts every fact it set, as one new changeset.
                </p>
              `
            : null}

          ${toast
            ? html`<status-toast .toast=${toast} .onDismiss=${dismissToast}></status-toast>`
            : null}
          ${confirmOpen
            ? html`
                <confirm-rollback-modal
                  .count=${selected.size}
                  .userLabel=${label}
                  .submitting=${submitting}
                  @modal-close=${handleConfirmCancel}
                  @rollback-confirmed-final=${handleConfirmed}
                ></confirm-rollback-modal>
              `
            : null}
        </div>
      </div>
    </main>
  `;
}

customElements.define(
  "user-activity-page",
  component(UserActivityPage as any, {
    useShadowDOM: false,
    observedAttributes: ["target_user_id", "username"],
  }),
);
export default UserActivityPage;
