import { component, useState, useEffect } from "haunted";
import "../../components/organizations-list/organizations-list.js";
import { MODAL_SIZE_WIDE } from "../../components/basic/modal.js";
import { html, nothing } from "lit-html";
import { useWebSocket } from "../../hooks/use-websocket.js";
import { useAuth } from "../../hooks/useAuth.js";
import { usePeople } from "../../hooks/usePeople.js";
import { useOrganizations } from "../../hooks/use-organizations.js";
import { useJurisdictionRoles } from "../../hooks/use-jurisdiction-roles.js";
import { jurisdictionOcdidToPath, jurisdictionOcdidToState } from "../../components/ocdid-utils.js";
import { activityUrl } from "./activity/activity-routes.js";
import { pipelineRunStatusChannel } from "../../schemas/pubsub-channels.js";

import "../../components/panel/panel.css";
import "./jurisdiction-page.css";
import "./jurisdiction-details.js";
import "./scrape-modal/scrape-modal.js";
import "./scrape-modal/name-config-form.js";
// Registered here, not in the render modules that use it, so those stay importable in tests without haunted.
import "../../components/status-badge.js";

import {
  triggerPipelineRun,
  fetchJurisdictionInFlight,
  fetchRosterSourceUrls,
  openJurisdictionPullRequest,
  setGovernmentForm,
  fetchMunicipalityList,
} from "../../api.js";
import {
  renderJurisdictionActions,
  renderJurisdictionHeader,
  renderJurisdictionStatus,
} from "./jurisdiction-header.js";
import { renderJurisdictionRail, renderVisitorRail } from "./jurisdiction-rail.js";
import { PageLinks, jurisdictionSection } from "../../components/section-nav/index.js";
import { buildPersonCards } from "../../components/people/person-cards.js";
import { groupCardsByOrganization, peopleIn } from "./roster-organization-grouping.js";
import { rosterLede } from "./jurisdiction-lede.js";
import { renderGoverningLaw } from "./governing-law/governing-law.js";
import { renderLaws } from "./governing-law/laws.js";
import { useLaws } from "./governing-law/use-laws.js";
import { renderRosterDisplay } from "./roster-section.js";
import { renderCountyLocalities } from "./county-localities.js";
import { isCountyOcdid, localitiesInCounty } from "./county-localities-model.js";
import type { Locality } from "../municipalities-page/county-index-model.js";
// The visitor rail's link lists.
import "../home-page/public-home.css";
import type { RosterSourceUrls } from "./scrape-modal/roster-source-urls.ts";
import "./roster-editor.js";
import {
  pendingReviews,
  peopleEditBlockers,
  jurisdictionEditBlockers,
  renderPendingReviews,
  editingBlockedReason,
  jurisdictionEditBlockedReason,
  IN_FLIGHT_ENTRY_TYPE,
  type InFlightEntry,
} from "./awaiting-review.js";

interface JurisdictionPageProps {
  jurisdiction_ocdid: string;
  jurisdiction_data: string;
}

const NO_IDS = new Set<string>();

// Issues nobody acts on from this page. A missing wikipedia link and a GEOID
// suffix-fallback match are both upstream matching noise, not something a
// maintainer fixes here, so surfacing them as a warning is pure cost. The
// GEOID case still explains itself — see the "Notes" row in the details panel.
const SUPPRESSED_ISSUES = new Set(["no_wiki_match", "geoid_mismatch"]);

// data.issues names a problem the scrape already detected; generated_comments
// explains it. Neither has ever been rendered, so both surface here.
function renderDataFlag(data: any) {
  const issues: string[] = (data?.issues ?? []).filter(
    (issue: string) => !SUPPRESSED_ISSUES.has(issue),
  );
  if (!issues.length) return nothing;
  const title = issues.map((issue) => issue.replace(/_/g, " ")).join(", ");

  return html`
    <div class="data-flag">
      <i
        class="fa-solid fa-triangle-exclamation data-flag__icon"
        aria-hidden="true"
      ></i>
      <div>
        <p class="data-flag__title">${title}</p>
        ${data?.generated_comments
          ? html`<p class="data-flag__body">${data.generated_comments}</p>`
          : nothing}
      </div>
    </div>
  `;
}

// A section, not a disclosure: this is what the record *is*, so it is always on
// screen. Only scrape history — an archive — stays collapsible.
function renderDetailsSection(
  jurisdictionData: any,
  canEditPermission: boolean,
  onSave: (form: any) => Promise<any>,
  onGovernmentFormChange: (value: string) => Promise<void>,
  blockedReason: string | null,
) {
  return html`
    <section class="pane">
      <civ-jurisdiction-details
        .data=${jurisdictionData?.data}
        .governmentForm=${jurisdictionData?.government_form}
        .governmentFormOptions=${jurisdictionData?.government_form_options ?? []}
        .openPullRequestUrl=${jurisdictionData?.open_pull_request_url ?? null}
        .canEditPermission=${canEditPermission}
        .onSave=${onSave}
        .onGovernmentFormChange=${onGovernmentFormChange}
        .blockedReason=${blockedReason}
      ></civ-jurisdiction-details>
    </section>
  `;
}

function JurisdictionPage({
  jurisdiction_ocdid,
  jurisdiction_data,
}: JurisdictionPageProps) {
  // Public page — nothing waits on permissions; each action gates itself and
  // appears once they land.
  const { user, permissions, loading: authLoading } = useAuth();
  const isSignedIn = !!user?.authenticated;
  const { people, isLoading: peopleLoading, refetch: refetchPeople } = usePeople(jurisdiction_ocdid);
  const [rosterSourceUrls, setRosterSourceUrls] = useState<RosterSourceUrls[]>([]);
  const [scrapeModalOpen, setScrapeModalOpen] = useState(false);
  const [manageOrgsOpen, setManageOrgsOpen] = useState(false);
  const hasEditPermission = !!permissions.can_edit_jurisdiction_data;
  // Its own flag, not `hasEditPermission` reused — creating a post is a distinct capability
  // that happens to sit at the same tier today, not the same permission as editing the
  // jurisdiction's own published data.
  // Only what is still in flight, plus two scalars. This used to fetch every changeset the
  // jurisdiction has ever had in order to derive four things from the array.
  const [inFlight, setInFlight] = useState<InFlightEntry[]>([]);
  const [publishedAtDate, setPublishedAtDate] = useState<string | null>(null);
  const [isTriggering, setIsTriggering] = useState(false);
  const [savedDetails, setSavedDetails] = useState<any>(null);
  const { organizations, reload: reloadOrganizations } = useOrganizations(jurisdiction_ocdid);
  const roles = useJurisdictionRoles(jurisdiction_ocdid);
  const [scrapeError, setScrapeError] = useState<string | null>(null);
  const [isEditing, setIsEditing] = useState(false);
  const [isRosterDirty, setIsRosterDirty] = useState(false);
  const isCounty = isCountyOcdid(jurisdiction_ocdid ?? "");
  const [stateLocalities, setStateLocalities] = useState<Locality[] | null>(null);

  // Only a county's page lists places, so only it loads the state's list.
  useEffect(() => {
    if (!isCounty) return;
    fetchMunicipalityList(jurisdictionOcdidToState(jurisdiction_ocdid), "local")
      .then((body: any) => setStateLocalities(body.data ?? []))
      .catch(() => setStateLocalities([]));
  }, [jurisdiction_ocdid]);

  useEffect(() => {
    if (!jurisdiction_ocdid) return;
    fetchJurisdictionInFlight(jurisdiction_ocdid)
      .then((body: any) => {
        setInFlight(body.data?.in_flight ?? []);
        setPublishedAtDate(body.data?.last_published_at ?? null);
      })
      .catch(() => setInFlight([]));
  }, [jurisdiction_ocdid]);

  // Keyed on `people` so a publish that refetches the roster refetches its pages too.
  useEffect(() => {
    if (!jurisdiction_ocdid) return;
    fetchRosterSourceUrls(jurisdiction_ocdid)
      .then((body: any) => setRosterSourceUrls(body.data))
      .catch(() => setRosterSourceUrls([]));
  }, [jurisdiction_ocdid, people]);

  const wsTopic = jurisdiction_ocdid
    ? pipelineRunStatusChannel(jurisdiction_ocdid)
    : null;
  const { data: pipelineRunStatus } = useWebSocket(wsTopic, {
    autoConnect: !!wsTopic,
  });

  const renderedData = jurisdiction_data ? JSON.parse(jurisdiction_data) : null;
  // Kept apart from `jurisdictionData`: each law write answers only its own row.
  const lawsState = useLaws(jurisdiction_ocdid, renderedData?.laws ?? []);
  // The page is server-rendered; a saved government form answers with the details as they now are.
  const jurisdictionData = renderedData && savedDetails ? { ...renderedData, ...savedDetails } : renderedData;
  // Split rather than decorate: a scrape in flight is a different thing from one waiting on a
  // reviewer, and only the first has a progress bar to show.
  const liveEntry = inFlight.find((entry) => entry.is_running);
  const awaitingReview = pendingReviews(inFlight);
  // Blocked independently: each kind only locks the file it already has in flight.
  const peopleBlockers = peopleEditBlockers(awaitingReview);
  const jurisdictionBlockers = jurisdictionEditBlockers(awaitingReview);

  const handleScrapeStartClick = async (details: any) => {
    setScrapeModalOpen(false);
    setIsTriggering(true);
    setScrapeError(null);
    try {
      const result = await triggerPipelineRun(
        jurisdictionData.data.id,
        jurisdictionData.data.name,
        details.data.url || jurisdictionData.data.url,
        details.data.sourceUrls,
      );
      const now = new Date().toISOString();
      const newEntry = {
        id: result.pipeline_run_id,
        entry_type: IN_FLIGHT_ENTRY_TYPE.PIPELINE_RUN,
        pipeline_run_status: result.status,
        pipeline_run_progress: 0,
        created_at: now,
        updated_at: now,
        change_url: null,
        branch_name: null,
        jurisdiction_ocdid,
      };
      setInFlight((prev: InFlightEntry[]) => [newEntry, ...prev]);
    } catch (err: any) {
      setScrapeError(err.message);
    } finally {
      setIsTriggering(false);
    }
  };

  const handleJurisdictionSave = async (formData: any) => {
    const result = await openJurisdictionPullRequest(jurisdiction_ocdid, formData);
    return result.data;
  };

  const handleGovernmentFormChange = async (governmentForm: string) => {
    const result = await setGovernmentForm(jurisdiction_ocdid, governmentForm);
    setSavedDetails(result.data);
    // A government form may have created organizations the roster groups by.
    reloadOrganizations();
  };

  // Both sources answer it themselves now — the socket payload and the in-flight row carry
  // `is_running`, so this no longer has to know which statuses are terminal.
  const isRunInProgress = pipelineRunStatus?.is_running ?? !!liveEntry;
  const activityHref = activityUrl(jurisdictionOcdidToPath(jurisdiction_ocdid));

  const canStartScrape = permissions.can_scrape;
  // The published roster, not the editor's unpublished edits: the intro and rail describe what is live.
  const publishedGroups = groupCardsByOrganization(
    buildPersonCards({
      existing: people ?? [],
      currentPeople: people ?? [],
      removedIds: NO_IDS,
      restoredIds: NO_IDS,
      issues: [],
    }),
    organizations,
    new Map(),
  );
  const peopledOrganizationNames = publishedGroups
    .filter((group) => group.cards.length)
    .map((group) => group.organization.name);

  const lede =
    peopleLoading || !jurisdictionData?.data?.name
      ? nothing
      : rosterLede(jurisdictionData.data.name, peopleIn(publishedGroups), peopledOrganizationNames);

  const countyLocalities =
    isCounty && stateLocalities !== null
      ? renderCountyLocalities(localitiesInCounty(stateLocalities, jurisdiction_ocdid))
      : nothing;

  const rosterEditor = html`<civ-roster-editor
    @roster-dirty-change=${(e: CustomEvent<boolean>) => setIsRosterDirty(e.detail)}
    .people=${people}
    .jurisdictionOcdid=${jurisdiction_ocdid}
    .canEdit=${!peopleBlockers.length}
    .canAssignMembership=${!peopleBlockers.length}
    .isLoading=${peopleLoading}
    .blockedReason=${editingBlockedReason(peopleBlockers)}
    .onPublished=${refetchPeople}
    .organizations=${organizations}
    .onOrganizationsChanged=${reloadOrganizations}
    .roles=${roles}
  ></civ-roster-editor>`;

  // Nothing until sign-in is known, so a maintainer never sees the visitor page first.
  if (authLoading) return nothing;
  return html`
    <div class="jurisdiction-page page-content" data-layout="mux">
      ${isSignedIn
        ? PageLinks(
            "jurisdiction",
            jurisdictionSection(jurisdictionOcdidToPath(jurisdiction_ocdid), activityHref),
            `/${jurisdictionOcdidToPath(jurisdiction_ocdid)}`,
          )
        : nothing}
      <div class="sectioned">
        ${isSignedIn
          ? renderJurisdictionRail({
              pending: renderPendingReviews(awaitingReview, jurisdiction_ocdid),
              actions: renderJurisdictionActions({
                name: jurisdictionData?.data?.name,
                ocdid: jurisdiction_ocdid,
                canStartScrape,
                isScrapeBlocked: peopleBlockers.length > 0,
                isRunInProgress: !!isRunInProgress || isTriggering,
                onScrapeClick: () => setScrapeModalOpen(true),
                canManageOrganizations: !!permissions.can_manage_organizations,
                onManageOrganizationsClick: () => setManageOrgsOpen(true),
                canEdit: hasEditPermission,
                isEditing,
                isRosterDirty,
                onEditClick: () => setIsEditing(!isEditing),
              }),
            })
          : renderVisitorRail(jurisdiction_ocdid, activityHref)}
        <div class="secbody">
          ${renderJurisdictionHeader({
            name: jurisdictionData?.data?.name,
            ocdid: jurisdiction_ocdid,
            lede,
            status: isSignedIn
              ? renderJurisdictionStatus({
                  isScraped: people?.length > 0,
                  hasUrl: !!jurisdictionData?.data?.url,
                  publishedAt: publishedAtDate,
                  activityHref,
                  isRunInProgress: !!isRunInProgress || isTriggering,
                })
              : nothing,
          })}
          ${isSignedIn ? renderDataFlag(jurisdictionData?.data) : nothing}
          ${scrapeError
            ? html`<p style="color: var(--diff-removed);">${scrapeError}</p>`
            : nothing}
          <div class="jurisdiction-page__body">
            ${isEditing ? rosterEditor : renderRosterDisplay(publishedGroups, roles, peopleLoading)}
            ${renderDetailsSection(
              jurisdictionData,
              isEditing && !jurisdictionBlockers.length,
              handleJurisdictionSave,
              handleGovernmentFormChange,
              isEditing ? jurisdictionEditBlockedReason(jurisdictionBlockers) : null,
            )}
            ${isSignedIn
              ? renderGoverningLaw(
                  jurisdictionData?.extras_governing_law ?? null,
                  jurisdictionData?.extras_organizations ?? null,
                  publishedGroups,
                )
              : nothing}
            ${isSignedIn ? renderLaws(lawsState.laws, !!permissions.can_write_config, lawsState.writing, lawsState.error, lawsState.handlers) : nothing}
            ${countyLocalities}
          </div>
        </div>
      </div>

      ${jurisdictionData
        ? html`<civ-scrape-modal
            .onStartScrape=${handleScrapeStartClick}
            .url=${jurisdictionData?.data?.url}
            .rosterSourceUrls=${rosterSourceUrls}
            .modalProps=${{
              open: scrapeModalOpen,
              onClose: () => setScrapeModalOpen(false),
              closeOnBackdropClick: true,
            }}
          ></civ-scrape-modal>`
        : nothing}

      <civ-modal
        .heading=${"Manage organizations"}
        .content=${html`<civ-organizations-list
          .jurisdictionOcdid=${jurisdiction_ocdid}
          .canManage=${!!permissions.can_manage_organizations}
        ></civ-organizations-list>`}
        .modalProps=${{
          open: manageOrgsOpen,
          onClose: () => setManageOrgsOpen(false),
          size: MODAL_SIZE_WIDE,
        }}
      ></civ-modal>
    </div>
  `;
}

customElements.define(
  "civ-jurisdiction-page",
  component(JurisdictionPage as any, {
    useShadowDOM: false,
    observedAttributes: ["jurisdiction_ocdid", "jurisdiction_data"],
  }),
);
