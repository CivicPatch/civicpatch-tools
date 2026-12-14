import { html, nothing } from "lit-html";
import { component, useEffect, useRef, useState } from "haunted";
import { dismissIssues, fetchJurisdictionIssues, fetchPipelineRunsByJurisdiction, flagIssue } from "../../../api.js";
import { useAuth } from "../../../hooks/useAuth.js";
import { jurisdictionOcdidToPath } from "../../../components/ocdid-utils.js";
import { PageLinks, RailFilterChoice, RailFilterGroup, jurisdictionSection } from "../../../components/section-nav/index.js";
import { renderSegmented } from "../../../components/segmented/segmented.js";
import { DANGER_VARIANT } from "../../../components/confirm-modal/confirm-modal.js";
import { PENDING, type Issue } from "../../issues-page/issue-row.js";
import type { PipelineCell } from "../../issues-page/outcomes/outcomes-model.js";
import type { IssueListRow } from "../../../schemas/issues.js";
import { activityUrl } from "../activity/activity-routes.js";
import { ISSUE_GROUP_KEYS, dismissConsequence, emptyGroups, groupQuery, withFlag, type IssueGroup } from "./group-issues.js";
import { placeCells } from "./issue-summary.js";
import { issueCells, renderIssuesTable, renderStepCells } from "./issues-view.js";
import { issuesUrl } from "./issues-routes.js";
import { stepCells } from "./step-cells.js";
import "../jurisdiction-page.css";
import "../../issues-page/issues-page.css";
import "../../issues-page/outcomes/outcomes.css";
import "../../issues-page/dismiss-modal.js";
import "./jurisdiction-issues.css";

// Constraint: one page per group, unpaged; past this the group says how many it left out.
const PER_KIND = 100;
const SORT_DESC = "desc";
const SORT_ASC = "asc";

// Contract: haunted passes observedAttributes through verbatim, so these are the template's attribute names.
interface PageProps {
  jurisdiction_ocdid: string;
  jurisdiction_name: string;
}

function JurisdictionIssuesPage({ jurisdiction_ocdid: jurisdictionOcdid, jurisdiction_name: jurisdictionName }: PageProps) {
  const { permissions } = useAuth();
  const jurisdictionPath = jurisdictionOcdidToPath(jurisdictionOcdid);
  const [archived, setArchived] = useState(false);
  const [sortDesc, setSortDesc] = useState(true);
  const [pipelines, setPipelines] = useState<PipelineCell[]>([]);
  const [groups, setGroups] = useState<IssueGroup[]>(emptyGroups);
  const latestLoad = useRef(0);
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const [openId, setOpenId] = useState<string | null>(null);
  const [dismissing, setDismissing] = useState<Issue | null>(null);
  const [confirmingBulk, setConfirmingBulk] = useState(false);
  const [bulkPending, setBulkPending] = useState(false);

  const load = () => {
    latestLoad.current += 1;
    const thisLoad = latestLoad.current;
    setLoading(true);
    setSelected([]);
    const ask = (key: IssueGroup["key"]): Promise<IssueGroup> =>
      fetchJurisdictionIssues({
        jurisdictionOcdid,
        ...groupQuery(key),
        archived,
        sort: sortDesc ? SORT_DESC : SORT_ASC,
        perPage: PER_KIND,
      }).then((listing: { data: IssueListRow[]; total: number }) => ({ key, issues: listing.data, total: listing.total }));
    Promise.all(ISSUE_GROUP_KEYS.map(ask))
      .then((loaded) => {
        if (thisLoad !== latestLoad.current) return;
        setGroups(loaded);
        setLoadFailed(false);
      })
      .catch(() => {
        if (thisLoad === latestLoad.current) setLoadFailed(true);
      })
      .finally(() => {
        if (thisLoad === latestLoad.current) setLoading(false);
      });
  };

  useEffect(load, [archived, sortDesc]);

  useEffect(() => {
    fetchPipelineRunsByJurisdiction(new URLSearchParams({ jurisdiction_ocdid: jurisdictionOcdid }))
      .then((r: { data: { cells: PipelineCell[] }[] }) => setPipelines(placeCells(r.data)))
      .catch(() => setPipelines([]));
  }, []);

  const steps = stepCells(pipelines, groups);
  const all: Issue[] = groups.flatMap((group) => group.issues);
  const selectable = all.filter((issue) => issue.status === PENDING);
  const allSelected = selectable.length > 0 && selected.length === selectable.length;

  const setFlag = (issueId: string, isFlagged: boolean) =>
    setGroups((current: IssueGroup[]) => withFlag(current, issueId, isFlagged));

  const handlers = {
    cells: issueCells,
    isSelected: (issue: Issue) => selected.includes(issue.id),
    onSelect: (issue: Issue) =>
      setSelected(selected.includes(issue.id) ? selected.filter((id) => id !== issue.id) : [...selected, issue.id]),
    onFlag: (issue: Issue, isFlagged: boolean) => {
      setFlag(issue.id, isFlagged);
      flagIssue(issue.id, isFlagged).catch(() => setFlag(issue.id, !isFlagged));
    },
    isOpen: (issue: Issue) => openId === issue.id,
    onDetails: (issue: Issue) => setOpenId(openId === issue.id ? null : issue.id),
    onDismiss: setDismissing,
  };

  const handleBulkDismiss = async () => {
    setBulkPending(true);
    try {
      await dismissIssues(selected);
      setConfirmingBulk(false);
      load();
    } catch (err) {
      console.error("Failed to dismiss issues:", err);
    } finally {
      setBulkPending(false);
    }
  };

  const picked = all.filter((issue) => selected.includes(issue.id));
  const modals = html`
    ${dismissing
      ? html`<issues-dismiss-modal
          .issue=${dismissing}
          @modal-close=${() => setDismissing(null)}
          @issue-dismissed=${() => {
            setDismissing(null);
            load();
          }}
        ></issues-dismiss-modal>`
      : nothing}
    ${confirmingBulk
      ? html`<civ-confirm-modal
          .heading=${`Dismiss ${selected.length} issues`}
          .message=${`${dismissConsequence(picked)} This cannot be undone from here.`}
          .confirmLabel=${bulkPending ? "Dismissing…" : `Dismiss ${selected.length}`}
          .variant=${DANGER_VARIANT}
          @confirm=${handleBulkDismiss}
          @cancel=${() => setConfirmingBulk(false)}
        ></civ-confirm-modal>`
      : nothing}
  `;

  const bulkBar = html`<div class="issues-page__bulk-bar">
    ${selected.length
      ? html`<span>${selected.length} selected</span>
          <button class="btn btn-sm destructive" @click=${() => setConfirmingBulk(true)}>Dismiss ${selected.length} selected</button>`
      : nothing}
    <span class="issues-page__sort">
      ${renderSegmented(
        "Sort",
        [
          { value: SORT_DESC, label: "newest" },
          { value: SORT_ASC, label: "oldest" },
        ],
        sortDesc ? SORT_DESC : SORT_ASC,
        (value) => setSortDesc(value === SORT_DESC),
      )}
    </span>
  </div>`;

  const body = loadFailed
    ? html`<p>Those issues could not be loaded.</p>`
    : html`${bulkBar}
        <div class="issues-page__table-scroll">
          ${renderIssuesTable(
            groups,
            steps,
            handlers,
            {
              allSelected,
              anySelectable: selectable.length > 0,
              onSelectAll: () => setSelected(allSelected ? [] : selectable.map((issue) => issue.id)),
            },
            () => setOpenId(null),
          )}
        </div>`;

  return html`
    <div class="jurisdiction-page issues-page page-content" data-layout="mux">
      ${PageLinks(
        "jurisdiction",
        jurisdictionSection(jurisdictionPath, activityUrl(jurisdictionPath), issuesUrl(jurisdictionPath), permissions),
        issuesUrl(jurisdictionPath),
      )}
      <div class="sectioned">
        <div class="sectioned__rail">
          <div class="rail-filters">
            ${RailFilterGroup("view", [
              RailFilterChoice("issues-view", { label: "active", checked: !archived, onChange: () => setArchived(false) }),
              RailFilterChoice("issues-view", { label: "archived", checked: archived, onChange: () => setArchived(true) }),
            ])}
          </div>
        </div>
        <div class="secbody">
          <div class="page-head">
            <h1 class="page-head__title">${jurisdictionName} issues</h1>
          </div>
          ${renderStepCells(steps, archived)}
          ${loading ? html`<p>Loading…</p>` : body}
        </div>
      </div>
    </div>
    ${modals}
  `;
}

customElements.define(
  "civ-jurisdiction-issues",
  component(JurisdictionIssuesPage as unknown as () => unknown, {
    useShadowDOM: false,
    observedAttributes: ["jurisdiction_ocdid", "jurisdiction_name"],
  }),
);
