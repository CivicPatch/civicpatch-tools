import { html, nothing } from "lit-html";
import { component, useState, useEffect, useCallback } from "haunted";
import "./jurisdiction-page.css";
import "../../components/status-toast/status-toast.js";
import "../../components/status-toast/status-toast.css";
import { useToast } from "../../hooks/use-toast.js";
import { renderBlockerList } from "../../components/blocker-list/blocker-list.js";
import { editJurisdictionRoster, generatePersonId } from "../../api.js";
import { fetchPeopleClaims } from "../../api.js";
import { usePeopleState } from "../../components/edit-people/hooks/use-people-state.js";
import {
  heldOfficesByPerson,
  rosterEditPayload,
} from "../../components/edit-people/roster-edit-payload.js";
import { emptyPerson } from "../../components/edit-people/people-editing.js";
import {
  blockingErrors,
  buildPersonCards,
  type PersonCard,
  cardKey,
} from "../../components/people/person-cards.js";
import { personEditorPropsFor } from "../../components/person-editor/editor-props.js";
import { focusOnMount } from "../../utils/focus-on-mount.js";
import { EMPTY_FROZEN } from "../../components/person-editor/frozen-fields.js";
import { renderRosterCards } from "./roster-section.js";
import type { Organization } from "../../components/organizations-list/organizations-model.js";
import type { RoleOption } from "../../components/posts-list/posts-model.js";
import { useRosterMemberships } from "../../hooks/use-roster-memberships.js";
import { officeEditsIn } from "../../components/person-editor/office-edits.js";
import { groupCardsByOrganization } from "./roster-organization-grouping.js";
import { hostDispatch } from "../../utils/host-dispatch.js";

export const ROSTER_ANCHOR = "roster";
// The page holds edit mode open while this is true, so unpublished edits are never hidden.
const DIRTY_CHANGE_EVENT = "roster-dirty-change";

interface RosterEditorProps {
  people: any[];
  jurisdictionOcdid: string;
  canEdit: boolean;
  canAssignMembership: boolean;
  isLoading: boolean;
  blockedReason: string | null;
  onPublished: () => void;
  organizations: Organization[];
  onOrganizationsChanged: () => void;
  roles: RoleOption[];
}

type PublishStage = "idle" | "publishing";

function publishLabel(blockerCount: number, stage: PublishStage): string {
  if (blockerCount) return `${blockerCount} to fix before publishing`;
  if (stage === "publishing") return "Publishing…";
  return "Publish changes";
}

function RosterEditor(host: RosterEditorProps & HTMLElement) {
  const {
    people,
    jurisdictionOcdid,
    canEdit,
    canAssignMembership,
    isLoading,
    blockedReason,
    onPublished,
    organizations,
    onOrganizationsChanged,
    roles,
  } = host;
  // No changeset: this page edits live data, so a claim applies to the published roster as soon
  // as the next publish re-derives it.
  const { memberships } = useRosterMemberships(jurisdictionOcdid);
  // Where "Add" was clicked for a not-yet-saved person, since they hold no post yet to place
  // them by. Session-local — once they're given an office their held post takes over.
  const [addedUnderOrg, setAddedUnderOrg] = useState<Map<string, string>>(
    new Map(),
  );
  const published = people ?? [];
  const state = usePeopleState({ people: published });
  const {
    currentPeople,
    removedIds,
    restoredIds,
    mergedInto,
    dirtyIds,
    dirty,
    peoplePatch,
    assignPeople,
    addPerson,
    updatePerson,
    handleRemove,
    handleUnremove,
    handleRestore,
    handleReset,
    handleResetAll,
  } = state;
  // The open row, keyed the way a card is: a person may sit on two bodies and appear under two
  // sections, and opening one must not open the other.
  const [openCardKey, setOpenCardKey] = useState<string | null>(null);
  const [focusFieldKey, setFocusFieldKey] = useState<string | null>(null);
  const [collapsedIds, setCollapsedIds] = useState<Set<string>>(new Set());
  const [publishStage, setPublishStage] = useState<PublishStage>("idle");
  const [publishError, setPublishError] = useState<string | null>(null);
  const isPublishing = publishStage !== "idle";
  const { toast, showSuccess, dismissToast } = useToast();
  useEffect(() => {
    assignPeople(published);
  }, [people]);
  useEffect(() => {
    hostDispatch(host, DIRTY_CHANGE_EVENT, dirty);
  }, [dirty]);
  const [claims, setClaims] = useState<Record<string, any[]>>({});
  useEffect(() => {
    if (!canEdit || !jurisdictionOcdid) return;
    fetchPeopleClaims(jurisdictionOcdid)
      .then((body) => setClaims(body.data ?? {}))
      .catch(() => setClaims({}));
  }, [jurisdictionOcdid, canEdit]);
  const cards: PersonCard[] = buildPersonCards({
    existing: published,
    currentPeople: currentPeople ?? [],
    removedIds,
    restoredIds,
    issues: [],
  });
  const blockers = blockingErrors(cards);
  const blockerTitle = blockers
    .map(
      (blocker) => `${blocker.name}, ${blocker.fieldLabel}: ${blocker.message}`,
    )
    .join("\n");
  // Same mechanism as review-session.ts: the opened field autofocuses once the inline editor
  // has mounted. Alt-arrow peer navigation went on 2026-09-24 with the scroll hijack it needed.
  const openRow = (key: string, fieldKey: string | null) => {
    const opening = openCardKey !== key;
    setOpenCardKey(opening ? key : null);
    setFocusFieldKey(opening ? fieldKey : null);
  };
  const handleOpenPerson = (card: PersonCard, fieldKey: string | null) =>
    openRow(cardKey(card), fieldKey);
  const focusOnOpen = useCallback(focusOnMount, [focusFieldKey]);
  const handlePersonSave = (id: string, updates: Record<string, unknown>) =>
    updatePerson(id, updates);
  const handleAdd = async (organizationId: string) => {
    const personId = await generatePersonId();
    setAddedUnderOrg((current) =>
      new Map(current).set(personId, organizationId),
    );
    addPerson(emptyPerson(personId, jurisdictionOcdid));
    openRow(cardKey({ personId, organizationId }), null);
  };
  const handlePublish = async () => {
    setPublishStage("publishing");
    setPublishError(null);
    try {
      // One call: the fields, the office picks and the removals are one answer about this
      // roster, so they are one payload under one changeset. With no changeset id it publishes
      // on the spot, which is what this button has always meant.
      await editJurisdictionRoster(
        jurisdictionOcdid,
        rosterEditPayload({
          patch: peoplePatch,
          officeEdits: groups.flatMap((group) =>
            officeEditsIn(group.cards, () => group.organization.id),
          ),
          removedIds,
          mergedInto,
          heldOffices: heldOfficesByPerson(cards),
        }),
      );
      setOpenCardKey(null);
      setFocusFieldKey(null);
      setPublishStage("idle");
      showSuccess("Changes published.");
      onPublished();
    } catch (err: any) {
      setPublishError(err.message ?? "Failed to publish.");
      setPublishStage("idle");
    }
  };
  const groups = groupCardsByOrganization(cards, organizations, addedUnderOrg);
  // Bound to the body whose section is rendering it, rather than looked up per person: one
  // person may appear under two sections, and each row is about that body's office.
  const editorForIn = (organization: Organization) => (card: PersonCard) => {
    const cardOrganization = {
      organizationId: organization.id,
      posts: organization.posts,
    };
    const base = personEditorPropsFor(card, {
      frozen: EMPTY_FROZEN,
      dirtyIds,
      isReadOnly: !canEdit,
      jurisdictionOcdid,
      posts: cardOrganization?.posts ?? [],
      organizationId: cardOrganization?.organizationId ?? "",
      roles,
      canAssignMembership,
      rosterMemberships: memberships,
      claims,
      overriddenSourceValues: {},
      isExpanded: (id: string) => !collapsedIds.has(id),
      onToggleExpand: () => {
        const next = new Set(collapsedIds);
        next.has(card.personId)
          ? next.delete(card.personId)
          : next.add(card.personId);
        setCollapsedIds(next);
      },
      onPersonSave: handlePersonSave,
      onRemovePerson: () => handleRemove([cardKey(card)]),
      onUnremovePerson: () => handleUnremove(cardKey(card)),
      onRestorePerson: handleRestore,
      onResetPerson: handleReset,
      cards: [],
      candidatesOpenFor: false,
      onToggleCandidates: () => {},
      onPickPartner: () => {},
    });
    return {
      ...base,
      focusField:
        cardKey(card) === openCardKey && focusFieldKey
          ? { key: focusFieldKey, attach: focusOnOpen }
          : null,
    };
  };
  // Add is per-organization — it's the section whose Add button placed a new person that
  // decides which body they're minted under. Discard/Publish stay shared: one dirty roster,
  // one PR, across every organization's cards.
  const addActionFor = (organization: Organization) =>
    canEdit
      ? html`<button
          class="btn-quiet"
          ?disabled=${isPublishing}
          @click=${() => handleAdd(organization.id)}
        >
          <i class="fa-solid fa-plus" aria-hidden="true"></i> Add a person to ${organization.name}
        </button>`
      : nothing;
  // Always present once editing is allowed — not just while dirty — so Discard/Publish never
  // pop in and out of the layout; disabling them says the same thing without the jump.
  const toolbar = canEdit
    ? html`<div class="pane__toolbar">
          ${toast
            ? html`<status-toast
                .toast=${toast}
                .onDismiss=${dismissToast}
              ></status-toast>`
            : nothing}
          <button
            class="btn-primary"
            ?disabled=${!dirty || isPublishing || blockers.length > 0}
            title=${blockers.length ? blockerTitle : ""}
            @click=${handlePublish}
          >
            ${publishLabel(blockers.length, publishStage)}
          </button>
          <button
            class="btn-quiet"
            ?disabled=${!dirty || isPublishing}
            @click=${handleResetAll}
          >
            Discard
          </button>
        </div>
        ${dirty ? renderBlockerList(blockers, "publishing") : nothing}
        ${publishError
          ? html`<p style="color: var(--diff-removed);">${publishError}</p>`
          : nothing}`
    : nothing;
  const body = html`${toolbar}
    ${blockedReason
      ? html`<p class="jurisdiction-section__blocked">
          <i class="fa-solid fa-lock" aria-hidden="true"></i> ${blockedReason}
        </p>`
      : nothing}
    ${isLoading
      ? html`<p class="jurisdiction-section__meta">Loading…</p>`
      : groups.map((group) =>
          renderRosterCards({
            group,
            actions: addActionFor(group.organization),
            onOpenPerson: canEdit ? handleOpenPerson : null,
            openCardKey: canEdit ? openCardKey : null,
            editorFor: canEdit ? editorForIn(group.organization) : null,
            roles,
            personHref: null,
            emptyPosts: [],
          }),
        )}`;
  return html`
    <div @post-created=${onOrganizationsChanged}>
      <section class="pane roster-pane" id=${ROSTER_ANCHOR}>${body}</section>
    </div>
  `;
}

customElements.define(
  "civ-roster-editor",
  component(RosterEditor as any, { useShadowDOM: false }),
);
