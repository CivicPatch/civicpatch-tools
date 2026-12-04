import { html, nothing } from "lit-html";
import { component, useState, useCallback } from "haunted";
import "../../components/review-overview/review-overview.js";
import "../../components/review/review-modal.js";
import "../../components/review-sidebar/review-sidebar.js";
import { focusOnMount } from "../../utils/focus-on-mount.js";
import { renderBlockerList } from "../../components/blocker-list/blocker-list.js";
import "../../components/source-content/source-content-debug-modal.js";
import { type Progress } from "./review-session-controls.js";
import "./review-session-controls.js";
import "./review-session-actions.js";
import { renderSessionTools } from "./review-session-tools.js";
import { useReviewPeople } from "./use-review-people.js";
import { updateParams } from "./use-review-session.js";
import { useLocalStorage } from "../../hooks/use-local-storage.js";
import { type PipelineRun, type ReviewSource } from "../../schemas/review-card.js";
import { dateStringToFriendly } from "../../utils/date-utils.js";
import {
  issueChecksKey,
  toggleCheck,
  unresolvedIssues,
  ISSUE_CHECKS_TTL_MS,
  type IssueChecks,
} from "../../components/review/issue-checks.js";
import { useFrozenFields } from "./use-frozen-fields.js";
import { useRosterMemberships } from "../../hooks/use-roster-memberships.js";
import { ReviewMode, type ReviewModeValue } from "./review-state.js";

const SAVED_MESSAGE = "Updates saved.";
const END_SESSION_EVENT = "end-session";
import {
  blockingErrors,
  buildPersonCards,
  cardFields,
  cardKey,
  duplicateIdsFor,
  type PersonCard,
} from "../../components/people/person-cards.js";
import {
  personEditorPropsFor,
  type EditorContextBase,
} from "../../components/person-editor/editor-props.js";
import {
} from "../review-routes.js";
import { useJurisdictionPosts } from "../../hooks/use-jurisdiction-posts.js";
import { useOrganizations } from "../../hooks/use-organizations.js";
import { useJurisdictionRoles } from "../../hooks/use-jurisdiction-roles.js";
import { officeEditsIn } from "../../components/person-editor/office-edits.js";
import type { PersonClaim } from "../../components/person-editor/field-provenance.js";
import {
  jurisdictionOcdidToPath,
  jurisdictionOcdidToState,
  stateNameForCode,
} from "../../components/ocdid-utils.js";

type CurrentEntry = {
  changeset_id: string;
  jurisdiction: {
    ocdid: string | null;
    name: string | null;
    path?: string | null;
    website_url?: string | null;
  };
  pr: {
    url: string | null;
    status: string | null;
    reviewState: string | null;
    number?: number | null;
  };
  mode: ReviewModeValue;
  pr_people: { existing: any[]; proposed: any[] };
  claims: Record<string, PersonClaim[]>;
  overriddenSourceValues?: Record<string, Record<string, unknown>>;
  review_data: any;
  source_content_urls: ReviewSource[];
  organizations_read: string[];
  pipeline_run: PipelineRun | null;
  is_read_only: boolean;
  has_next: boolean;
};

type ReviewSessionHost = HTMLElement & {
  progress: Progress;
  hasSession: boolean;
  currentEntry: CurrentEntry | null;
  // The changeset whose last save succeeded, not a flag: navigating to another card shows no
  // notice without anything having to clear one.
  savedChangesetId: string | null;
  error: string | null;
  canReject: boolean;
  canViewSourceDebug: boolean;
  isRejecting: boolean;
  canAssignMembership: boolean;
};

function ReviewSession(host: ReviewSessionHost) {
  const {
    progress,
    hasSession,
    currentEntry,
    savedChangesetId,
    error,
    canReject,
    canViewSourceDebug,
    isRejecting,
    canAssignMembership,
  } = host;
  const {
    jurisdiction,
    pr,
    mode,
    pr_people,
    claims,
    overriddenSourceValues,
    review_data,
    source_content_urls,
    pipeline_run,
    is_read_only,
    has_next,
  } = currentEntry ?? ({} as Partial<CurrentEntry>);
  const {
    ocdid: jurisdictionOcdid,
    name: jurisdictionName,
    website_url: jurisdictionWebsiteUrl,
  } = jurisdiction ?? {};
  const jurisdictionStateName = stateNameForCode(
    jurisdictionOcdidToState(jurisdictionOcdid ?? ""),
  );
  const jurisdictionTitle = jurisdictionStateName
    ? `${jurisdictionName}, ${jurisdictionStateName}`
    : jurisdictionName;
  const { posts, reload: reloadPosts } = useJurisdictionPosts(jurisdictionOcdid);
  // The body a newly created post lands in. A review can span bodies now, so this stays the
  // first-sorted one until the picker carries its own organization select (step 9's UI half).
  const { organizations } = useOrganizations(jurisdictionOcdid);
  const organizationId = organizations[0]?.id ?? "";
  const roles = useJurisdictionRoles(jurisdictionOcdid ?? "");
  const { url: publishedUrl, status: reviewStatus = null } = pr ?? {};
  const isBaseline = mode === ReviewMode.BASELINE;
  const {
    currentPeople,
    dirtyIds,
    removedIds,
    restoredIds,
    mergedInto,
    dirty,
    peoplePatch,
    handleAdd,
    handleReset,
    handleRemove,
    handleUnremove,
    handleRestore,
    updatePerson,
    mergePeople,
  } = useReviewPeople(currentEntry);
  const [debugOpen, setDebugOpen] = useState(false);
  // Admins only get the copies; a card with none would open a modal that can only fail.
  const hasSourceContent = Boolean(
    source_content_urls?.some((source) => source.markdown || source.html),
  );
  const changesetId = currentEntry?.changeset_id ?? null;
  const allIssues = review_data?.issues ?? [];
  const [issueChecks, setIssueChecks] = useLocalStorage(
    issueChecksKey(changesetId ?? "none"),
    {},
    { ttl: ISSUE_CHECKS_TTL_MS },
  ) as [IssueChecks, (next: IssueChecks) => void];
  const handleToggleIssue = (issue: any) =>
    setIssueChecks(toggleCheck(issueChecks, issue));
  const cards = buildPersonCards({
    existing: pr_people?.existing ?? [],
    currentPeople: currentPeople ?? [],
    removedIds,
    restoredIds,
    issues: unresolvedIssues(allIssues, issueChecks),
  });
  const frozen = useFrozenFields(changesetId, cardFields(cards));
  // Filed under the changeset being reviewed, so dismissing the review takes the claim with it.
  const { memberships } = useRosterMemberships(
    jurisdictionOcdid,
    changesetId,
  );
  const duplicateIds = duplicateIdsFor({
    existing: pr_people?.existing ?? [],
    currentPeople: currentPeople ?? [],
  });
  const blockers = blockingErrors(cards);
  // Keyed the way a card is, not by person id: a changeset that read two organizations has a
  // row for each, and opening one must not open the other.
  const [openCardKey, setOpenCardKey] = useState<string | null>(null);
  const [expandedIds, setExpandedIds] = useState<Set<string>>(new Set());
  const [focusFieldKey, setFocusFieldKey] = useState<string | null>(null);
  const handleOpenPerson = (card: PersonCard, fieldKey: string | null) => {
    const key = cardKey(card);
    const opening = openCardKey !== key;
    setOpenCardKey(opening ? key : null);
    setFocusFieldKey(opening ? fieldKey : null);
  };
  // Whoever the caller has in hand is a person, not a row — Add has just minted them and merge
  // has just made one of two, so the row to open is whichever one the rebuilt cards give them.
  const openByPersonId = (personId: string) => {
    const card = cards.find((c) => c.personId === personId);
    setOpenCardKey(card ? cardKey(card) : personId);
    setFocusFieldKey(null);
  };
  const focusOnOpen = useCallback(focusOnMount, [focusFieldKey]);
  const editorFor = (card: (typeof cards)[number]) => {
    const base = personEditorPropsFor(card, {
      ...editorContext,
      isExpanded: (id: string) => expandedIds.has(id),
      onToggleExpand: () => {
        const next = new Set(expandedIds);
        next.has(card.personId)
          ? next.delete(card.personId)
          : next.add(card.personId);
        setExpandedIds(next);
      },
    });
    return {
      ...base,
      focusField:
        cardKey(card) === openCardKey && focusFieldKey
          ? { key: focusFieldKey, attach: focusOnOpen }
          : null,
    };
  };
  const handlePersonSave = (id: string, updates: Record<string, unknown>) =>
    updatePerson(id, updates);
  // Handed to `review-session-actions`, which folds it into the same `publish`/`save` event
  // that already carries `peoplePatch` — the page applies both under one action.
  //
  // Each card names its own organization since 9b(c). Reading the changeset's instead left a
  // card about any other one diffing its pick against nothing: `heldOffice` filters by
  // organization, found none, and the pick was dropped.
  const officeEdits = officeEditsIn(
    cards,
    (card) => card.organizationId ?? organizationId,
  );
  const [candidatesOpen, setCandidatesOpen] = useState(false);
  const handleToggleCandidates = () => setCandidatesOpen((open) => !open);
  // The anchor outlives the partner: merge is a *screen* in the person's modal, so going Back
  // from it returns to that person rather than closing the whole thing. One state with a
  // nullable partner is what keeps the two apart — `mergeAnchorId` is what holds the modal open.
  const [pendingMerge, setPendingMerge] = useState<{
    anchorId: string;
    partnerId: string | null;
  } | null>(null);
  const mergeAnchorId = pendingMerge?.anchorId ?? null;
  const handlePickPartner = (anchorId: string, partnerId: string) => {
    setCandidatesOpen(false);
    setPendingMerge({ anchorId, partnerId });
  };
  const clearPendingMerge = () => setPendingMerge(null);
  const backFromMerge = () =>
    setPendingMerge((current) => (current ? { ...current, partnerId: null } : null));
  const handleMergePeople = (
    survivorId: string,
    absorbedId: string,
    merged: Record<string, unknown>,
  ) => {
    setPendingMerge(null);
    mergePeople(survivorId, absorbedId, merged);
    openByPersonId(survivorId);
  };
  const handleAddPerson = async () => {
    const personId = await handleAdd();
    openByPersonId(personId);
  };
  const handleResetPerson = (id: string) => handleReset(id);
  const handleRemovePerson = (id: string) => handleRemove([id]);
  const editorContext: EditorContextBase = {
    frozen,
    dirtyIds,
    isReadOnly: !!is_read_only,
    jurisdictionOcdid,
    posts,
    organizationId,
    roles,
    canAssignMembership,
    rosterMemberships: memberships,
    claims: claims ?? {},
    overriddenSourceValues: overriddenSourceValues ?? {},
    onPersonSave: handlePersonSave,
    onRemovePerson: handleRemovePerson,
    onUnremovePerson: handleUnremove,
    onRestorePerson: handleRestore,
    onResetPerson: handleResetPerson,
    cards,
    candidatesOpenFor: candidatesOpen,
    onToggleCandidates: handleToggleCandidates,
    onPickPartner: handlePickPartner,
  };
  return html`
    <div class="review-session page-content" data-layout="mux" @post-created=${reloadPosts}>
      <div class="sectioned">
        <div class="sectioned__rail">
          ${hasSession
            ? html`<section class="rail-section">
                <div class="secnav__group">session</div>
                <review-session-controls
                  .progress=${progress}
                  .hasSession=${hasSession}
                  .hasNext=${has_next}
                ></review-session-controls>
              </section>`
            : nothing}
          <section class="rail-section">
            <div class="secnav__group">actions</div>
            ${renderSessionTools({
              hasSession,
              canDebug: canViewSourceDebug && hasSourceContent,
              changesetId,
              onEnd: () => host.dispatchEvent(new CustomEvent(END_SESSION_EVENT, { bubbles: true, composed: true })),
              onDebug: () => setDebugOpen(true),
            })}
          </section>
          <review-sidebar
            .issues=${allIssues}
            .checks=${issueChecks}
            .turnover=${review_data?.people_by_source ?? []}
            @toggle-issue=${(e: CustomEvent) => handleToggleIssue(e.detail.issue)}
          ></review-sidebar>
        </div>
        <div class="secbody">
          <div class="review-session__head">
            <div class="review-session__pr-meta">
              ${jurisdictionName
                ? html`<a
                    class="review-session__jurisdiction"
                    href="/${jurisdictionOcdidToPath(jurisdiction?.path)}"
                    target="_blank"
                    rel="noopener"
                    >${jurisdictionTitle}</a
                  >`
                : nothing}
              ${jurisdictionWebsiteUrl
                ? html`<a
                    class="review-session__jurisdiction-website"
                    href=${jurisdictionWebsiteUrl}
                    target="_blank"
                    rel="noopener"
                  >
                    ${jurisdictionWebsiteUrl}
                    <i class="fa-solid fa-arrow-up-right-from-square"></i>
                  </a>`
                : nothing}
              ${pipeline_run
                ? html`<span class="review-session__scraped">scraped ${dateStringToFriendly(pipeline_run.created_at)}</span>`
                : nothing}
              ${publishedUrl
                ? html`<a class="review-session__published" href=${publishedUrl} target="_blank" rel="noopener"
                    >View published data</a
                  >`
                : nothing}
            </div>
            ${is_read_only
              ? html`<span class="review-session__status-banner review-session__status-banner--${reviewStatus}">
                  ${reviewStatus}
                </span>`
              : nothing}
            <review-session-actions
              .isReadOnly=${!!is_read_only}
              .dirty=${dirty}
              .peoplePatch=${peoplePatch}
              .blockers=${blockers}
              .canReject=${canReject}
              .isRejecting=${isRejecting}
              .officeEdits=${officeEdits}
              .removedIds=${[...removedIds]}
              .mergedInto=${mergedInto}
              .cards=${cards}
            ></review-session-actions>
          </div>
          ${error ? html`<p class="review-session__error">${error}</p>` : ""}
          ${is_read_only ? nothing : renderBlockerList(blockers, "approving")}
          ${savedChangesetId === changesetId && !dirty
            ? html`<p class="review-session__saved" role="status" aria-live="polite">
                ${SAVED_MESSAGE}
              </p>`
            : ""}
          ${duplicateIds.length
            ? html`<div class="review-session__duplicate-banner">
                <strong>
                  ${duplicateIds.length}
                  record${duplicateIds.length === 1 ? "" : "s"} share an id with
                  another on this card.
                </strong>
                Only one of each pair is shown, and publishing will send only that
                one. Ids: ${duplicateIds.join(", ")}.
              </div>`
            : nothing}
          ${isBaseline
            ? html`<div class="review-session__baseline-banner">
                <strong
                  >First capture for
                  ${jurisdictionName ?? "this jurisdiction"}.</strong
                >
                Nothing to compare against yet. Publishing creates these records
                for the first time.
              </div>`
            : ""}
          <review-overview
            .cards=${cards}
            .isReadOnly=${is_read_only}
            .onOpenPerson=${handleOpenPerson}
            .onAdd=${handleAddPerson}
            .openCardKey=${openCardKey}
            .editorFor=${editorFor}
            .posts=${posts}
            .roles=${roles}
            .claims=${claims ?? {}}
            .overriddenSourceValues=${overriddenSourceValues ?? {}}
            .organizations=${organizations}
            .sources=${source_content_urls}
            .organizationsRead=${currentEntry?.organizations_read ?? []}
            .mergedInto=${mergedInto}
          ></review-overview>
        </div>
      </div>
      <review-modal
        .cards=${cards}
        .posts=${posts}
        .openPersonId=${mergeAnchorId}
        .focusFieldKey=${null}
        .editor=${editorFor}
        .isReadOnly=${!!is_read_only}
        .onClose=${clearPendingMerge}
        .mergePartner=${pendingMerge?.partnerId
          ? (cards.find((c) => c.personId === pendingMerge.partnerId) ?? null)
          : null}
        .onMergeBack=${backFromMerge}
        .onMerge=${handleMergePeople}
      ></review-modal>
      ${debugOpen
        ? html`
            <source-content-debug-modal
              .sourceContentUrls=${source_content_urls}
              @modal-close=${() => setDebugOpen(false)}
            ></source-content-debug-modal>
          `
        : null}
    </div>
  `;
}

customElements.define(
  "review-session",
  component(ReviewSession as unknown as () => unknown, { useShadowDOM: false }),
);
