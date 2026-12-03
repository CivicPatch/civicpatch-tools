import "../../components/panel/panel.css";
import { html } from "lit-html";
import { component, useState, useEffect } from "haunted";
import { ref } from "lit/directives/ref.js";
import { fetchJobIssues, flagIssue, dismissIssues } from "../../api.js";
import { Pagination, PER_PAGE_OPTIONS } from "../../components/pagination/index.js";
import { usePagerRef } from "../../hooks/use-pager-ref.js";
import { renderSegmented } from "../../components/segmented/segmented.js";
import { DANGER_VARIANT } from "../../components/confirm-modal/confirm-modal.js";
import { IssueRow, PENDING, type Issue } from "./issue-row.js";
import { SECTIONS } from "./issue-sections.js";
import { renderInlineDetail } from "../../components/inline-detail/inline-detail.js";
import { formatIssueType } from "./utils.js";
import "./dismiss-modal.js";
import "./issue-details.js";

const SECTION_TOGGLE_EVENT = "section-toggle";
const DEFAULT_PER_PAGE = PER_PAGE_OPTIONS[0];

// Each section prefixes its own, so one link can carry both sections' state.
export const PAGE = "page";
const PER_PAGE = "per_page";
export const TAGS = "tags";
const SORT = "sort";
const SORT_DESC = "desc";
const SORT_ASC = "asc";

type SectionHost = HTMLElement & {
  kind: string;
  stateCode: string;
  // One pipeline's issues, or every pipeline's; run issues only.
  pipelineKind: string | null;
  open: boolean;
  archived: boolean;
  tags: string[];
};

export const sectionParam = (kind: string, name: string) => `${SECTIONS[kind].urlPrefix}_${name}`;

export function readParam(name: string, fallback = "") {
  return new URLSearchParams(window.location.search).get(name) ?? fallback;
}

export function setParams(entries: Record<string, string | null>) {
  const params = new URLSearchParams(window.location.search);
  for (const [key, value] of Object.entries(entries)) {
    if (value === null) params.delete(key);
    else params.set(key, value);
  }
  window.history.pushState({}, "", `${window.location.pathname}?${params}`);
}

function IssuesSection(host: SectionHost) {
  const { kind, stateCode, pipelineKind, open, archived: showArchived, tags: tagFilter } = host;
  const config = SECTIONS[kind];
  const key = (name: string) => sectionParam(kind, name);

  const [issues, setIssues] = useState<Issue[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(() => Math.max(1, parseInt(readParam(key(PAGE), "1"), 10) || 1));
  const [perPage, setPerPage] = useState(() => {
    const stored = parseInt(readParam(key(PER_PAGE)), 10);
    return PER_PAGE_OPTIONS.includes(stored) ? stored : DEFAULT_PER_PAGE;
  });
  const [sortDesc, setSortDesc] = useState(() => readParam(key(SORT)) !== SORT_ASC);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const [bulkPending, setBulkPending] = useState(false);
  const [confirmingBulk, setConfirmingBulk] = useState(false);
  const [detailsIssue, setDetailsIssue] = useState<Issue | null>(null);
  const [dismissIssue, setDismissIssue] = useState<Issue | null>(null);
  const { listRef: sectionRef, scrollToTop } = usePagerRef<HTMLElement>();

  const load = () => {
    setLoading(true);
    // Selection is page-scoped: whatever the list becomes, nothing invisible stays checked.
    setSelected([]);
    fetchJobIssues(tagFilter, page, perPage, sortDesc ? SORT_DESC : SORT_ASC, stateCode, showArchived, kind, pipelineKind)
      .then((r) => { setIssues(r.data || []); setTotal(r.total || 0); })
      .catch(console.error)
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (!open) return;
    load();
  }, [open, page, perPage, tagFilter, sortDesc, stateCode, pipelineKind, showArchived]);

  const selectable = issues.filter((i) => i.status === PENDING);
  const allSelected = selectable.length > 0 && selected.length === selectable.length;

  const rowHandlers = {
    cells: config.cells,
    isSelected: (issue: Issue) => selected.includes(issue.id),
    onSelect: (issue: Issue) =>
      setSelected(
        selected.includes(issue.id)
          ? selected.filter((s) => s !== issue.id)
          : [...selected, issue.id],
      ),
    onFlag: (issue: Issue, is_flagged: boolean) => {
      setIssues(issues.map((i) => (i.id === issue.id ? { ...i, is_flagged } : i)));
      flagIssue(issue.id, is_flagged).catch(() => {
        setIssues(issues.map((i) => (i.id === issue.id ? { ...i, is_flagged: !is_flagged } : i)));
      });
    },
    isOpen: (issue: Issue) => detailsIssue?.id === issue.id,
    onDetails: (issue: Issue) => setDetailsIssue(detailsIssue?.id === issue.id ? null : issue),
    onDismiss: setDismissIssue,
  };

  const handleDismissed = (e: CustomEvent) => {
    setDismissIssue(null);
    setIssues(issues.filter((i) => i.id !== e.detail.issue_id));
    setTotal(total - 1);
  };

  const handleBulkDismiss = async () => {
    setBulkPending(true);
    try {
      await dismissIssues(selected);
      setConfirmingBulk(false);
      // Reload rather than splice, so the page refills from what is left.
      load();
    } catch (err) {
      console.error("Failed to dismiss issues:", err);
    } finally {
      setBulkPending(false);
    }
  };

  const goToPage = (next: number) => {
    setPage(next);
    setParams({ [key(PAGE)]: String(next) });
    scrollToTop();
  };

  const applyFilters = (next: { sort?: boolean; perPage?: number }) => {
    const sort = next.sort ?? sortDesc;
    const size = next.perPage ?? perPage;
    setSortDesc(sort);
    setPerPage(size);
    setPage(1);
    setParams({
      [key(PAGE)]: "1",
      [key(PER_PAGE)]: String(size),
      [key(SORT)]: sort ? SORT_DESC : SORT_ASC,
    });
  };

  // Always shown, so the sort sits in one place whether or not anything is selected.
  const bulkBar = html`
    <div class="issues-page__bulk-bar">
      ${selected.length
        ? html`
          <span>${selected.length} selected on this page</span>
          <button class="btn btn-sm destructive" @click=${() => setConfirmingBulk(true)}>
            Dismiss ${selected.length} selected
          </button>
        `
        : null}
      <span class="issues-page__sort">
        ${renderSegmented(
          "Sort",
          [
            { value: SORT_DESC, label: "newest" },
            { value: SORT_ASC, label: "oldest" },
          ],
          sortDesc ? SORT_DESC : SORT_ASC,
          (value) => applyFilters({ sort: value === SORT_DESC }),
        )}
      </span>
    </div>
  `;

  const table = html`
    <table class="issues-page__issues-table">
      <thead>
        <tr>
          <th class="issues-page__issue-select">
            <input
              type="checkbox"
              .checked=${allSelected}
              ?disabled=${selectable.length === 0}
              @change=${() => setSelected(allSelected ? [] : selectable.map((i) => i.id))}
              aria-label="Select every issue on this page"
            />
          </th>
          ${config.columns.map((c) => html`<th>${c}</th>`)}
          <th>Jurisdiction</th>
          <th class="issues-page__issue-flag">Flagged</th>
          <th>Date</th>
          <th>Actions</th>
        </tr>
      </thead>
      <tbody>
        ${issues.length === 0
          ? html`<tr><td colspan=${config.columns.length + 5}>${config.empty}</td></tr>`
          : issues.map((issue) => html`
              ${IssueRow(issue, rowHandlers)}
              ${detailsIssue?.id === issue.id
                ? html`<tr>
                    <td colspan=${config.columns.length + 5}>
                      ${renderInlineDetail(
                        formatIssueType(issue.issue_type),
                        "close",
                        () => setDetailsIssue(null),
                        html`<issue-details .issue=${issue}></issue-details>`,
                      )}
                    </td>
                  </tr>`
                : null}
            `)}
      </tbody>
    </table>
    ${Pagination({
      page,
      totalPages: Math.ceil(total / perPage),
      onPrevious: () => goToPage(page - 1),
      onNext: () => goToPage(page + 1),
      perPage,
      onPerPageChange: (size: number) => applyFilters({ perPage: size }),
    })}
  `;

  const modals = html`
    ${dismissIssue
      ? html`<issues-dismiss-modal
          .issue=${dismissIssue}
          @modal-close=${() => setDismissIssue(null)}
          @issue-dismissed=${handleDismissed}
        ></issues-dismiss-modal>`
      : null}
    ${confirmingBulk
      ? html`<civ-confirm-modal
          .title=${`Dismiss ${selected.length} issues`}
          .message=${`${config.consequence} This cannot be undone from here.`}
          .confirmLabel=${bulkPending ? "Dismissing…" : `Dismiss ${selected.length}`}
          .variant=${DANGER_VARIANT}
          @confirm=${handleBulkDismiss}
          @cancel=${() => setConfirmingBulk(false)}
        ></civ-confirm-modal>`
      : null}
  `;

  return html`
    <section class="pane issues-page__section" ${ref(sectionRef)}>
      <button
        type="button"
        class="pane__title issues-page__cap"
        aria-expanded=${open ? "true" : "false"}
        @click=${() => host.dispatchEvent(new CustomEvent(SECTION_TOGGLE_EVENT, { bubbles: true, composed: true }))}
      >
        <b>${showArchived ? config.archivedTitle : config.title}</b>
        <span>${total || ""}</span>
        <i class="pane__title-right fa-solid fa-chevron-down btn-icon${open ? " btn-icon--rotated" : ""}" aria-hidden="true"></i>
      </button>
      ${open ? html`${bulkBar}${loading ? html`<div>Loading…</div>` : table}` : null}
    </section>
    ${modals}
  `;
}

customElements.define(
  "issues-section",
  component(IssuesSection as unknown as () => unknown, { useShadowDOM: false }),
);
