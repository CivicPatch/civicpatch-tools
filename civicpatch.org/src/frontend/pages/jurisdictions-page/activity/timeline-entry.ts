// One changeset on a jurisdiction's timeline: what it was, how it ended, and what it did to
// the roster. Collapsed to a scannable line, expanded to the full list.
//
// Replaces civ-history-modal — the ids it showed live in the expanded body, behind the admin
// check, rather than behind a second surface reached by clicking a date.

import { component, useState } from "haunted";
import { authorDisplayMode } from "../../home-page/recent-activity.js";
import { html, nothing } from "lit-html";
import "./timeline.css";
import "./history.css";
import "./scrape-pages.ts";
import {
  dateStringToFriendly,
  durationBetween,
} from "../../../utils/date-utils.js";
import { jurisdictionOcdidToState } from "../../../components/ocdid-utils.js";
import { issueDataRows } from "../../../components/issue-data/issue-data.js";
import type { RunIssue } from "../../../schemas/issues.js";
import { LOGIN_PATH, reviewSessionUrl } from "../../review-routes.js";
import {
  renderChangeBadge,
  renderChangeRow,
  type RosterChange,
} from "../../../components/roster-change/index.js";
import { countOf } from "../jurisdiction-lede.js";

// Re-exported: `timeline.ts` and the activity page type their entries from here, and a roster
// change is part of that shape.
export type { FieldChange, RosterChange } from "../../../components/roster-change/index.js";

// Backend outcomes: `published`, `pending`, a DismissalReason, or `unknown`.
const PENDING_OUTCOME = "pending";
const SUPERSEDED_OUTCOME = "superseded";

// Collapsed rows stay one line tall; the rest are behind the disclosure.
const SHOWN_BADGES = 3;

// An issue is still actionable only while pending; the rest are history.
const PENDING_ISSUE = "pending";

export interface TimelineIssue {
  status: string;
  issue: RunIssue;
}

export interface TimelineEntry {
  changeset_id: string;
  created_at: string;
  updated_at: string;
  pipeline_run_started_at?: string | null;
  pipeline_run_finished_at?: string | null;
  dismissed_reason?: string | null;
  issues?: TimelineIssue[];
  kind: string | null;
  change_url: string | null;
  outcome: string;
  resolved_by: string | null;
  pipeline_run_status: string | null;
  changes: RosterChange[];
  // Null except for admins, and for a changeset no run produced.
  cost_usd: number | null;
  cost_without_cache_usd: number | null;
  // Null for a changeset no run produced.
  pages_cached: number | null;
  pages_total: number | null;
}

const KIND_LABEL: Record<string, string> = {
  scrape: "Scrape",
  sheet_import: "Import",
  roster_edit: "Edit",
  jurisdiction_edit: "Details",
};

const OUTCOME_LABEL: Record<string, string> = {
  published: "Published",
  pending: "Awaiting review",
  rejected: "Rejected",
  errored: "Errored",
  cancelled: "Cancelled",
  superseded: "Superseded",
  unknown: "Dismissed",
};

// Per-outcome, because "nothing changed" and "nothing was produced" are opposite results that
// a single line would flatten into the same sentence.
const QUIET_NOTE: Record<string, string> = {
  // A scrape that re-confirms the roster publishes, moving nothing — the most common scrape
  // outcome, which without this read "No roster changes."
  published: "The roster was re-confirmed. Nothing to review.",
  errored: "The scrape failed before producing a roster.",
  cancelled: "Stopped before it produced a roster.",
  rejected: "Rejected. Nothing it proposed was applied.",
  unknown: "Dismissed with no recorded reason.",
};

const quietNote = (outcome: string) =>
  QUIET_NOTE[outcome] ?? "No roster changes.";

// Only a scrape has a pipeline run. An import or a hand edit has no duration to report, and
// the changeset's own timestamps are not one — it is minted at ingest with created_at ==
// updated_at, which read 0s for a run that took nine minutes.
const pipelineRunDuration = (entry: TimelineEntry) =>
  entry.pipeline_run_started_at && entry.pipeline_run_finished_at
    ? durationBetween(entry.pipeline_run_started_at, entry.pipeline_run_finished_at)
    : null;

const ISSUE_LABEL: Record<string, string> = {
  cost_cap_reached: "stopped at its cost cap",
  time_cap_reached: "stopped at its time cap",
  fewer_than_expected: "found fewer than expected",
  no_roster_found: "found no roster",
  domain_inactive: "domain inactive",
  domain_navigation_error: "could not navigate the site",
  pipeline_error: "pipeline error",
  user_reported: "reported by a reviewer",
};

const issueLabel = (issue: TimelineIssue) =>
  ISSUE_LABEL[issue.issue.issue_type] ?? issue.issue.issue_type;

// What the run reported, whatever became of it since. Listing only open ones hid the reason on
// every dismissed entry, since dismissing settles them.
function renderIssues(entry: TimelineEntry) {
  const issues = entry.issues ?? [];
  if (!issues.length) return nothing;
  return html`
    <span class="tl-entry__issues">
      ${issues.map(
        (issue) => html`
          <span
            class="tl-entry__issue${issue.status === PENDING_ISSUE
              ? " tl-entry__issue--open"
              : ""}"
            >${issueLabel(issue)}</span
          >
        `,
      )}
    </span>
  `;
}

// The payload behind each label: `pipeline_error` alone says nothing.
function renderIssueDetails(entry: TimelineEntry) {
  const issues = entry.issues ?? [];
  if (!issues.length) return nothing;
  return html`
    <div class="tl-issue-details">
      ${issues.map(
        (issue) => html`
          <div class="tl-issue-detail">
            <span class="tl-issue-detail__label">${issueLabel(issue)}</span>
            ${issue.status !== PENDING_ISSUE
              ? html`<span class="tl-quiet">${issue.status}</span>`
              : nothing}
            ${issueDataRows(issue.issue).map(
              ([label, value]) => html`
                <span class="tl-issue-detail__field">${label}: ${value}</span>
              `,
            )}
          </div>
        `,
      )}
    </div>
  `;
}

const dollars = (amount: number) => `$${amount.toFixed(4)}`;

// "$0.0000 spent, $0.0422 without cache".
function renderCost(entry: TimelineEntry) {
  if (entry.cost_usd === null) return nothing;
  const parts = [`${dollars(entry.cost_usd)} spent`];
  if (entry.pages_cached && entry.cost_without_cache_usd !== null) {
    parts.push(`${dollars(entry.cost_without_cache_usd)} without cache`);
  }
  return html`<span class="tl-quiet">${parts.join(", ")}</span>`;
}

// "12 pages, 9 unchanged". Runs from before pages were recorded count 0, and say nothing.
function renderPageCounts(entry: TimelineEntry) {
  if (!entry.pages_total) return nothing;
  const unchanged = entry.pages_cached ? `, ${entry.pages_cached} unchanged` : "";
  return html`<span class="tl-quiet">${countOf(entry.pages_total, "page", "pages")}${unchanged}</span>`;
}

function renderSummaryChanges(entry: TimelineEntry) {
  if (!entry.changes.length) {
    return html`
      <span class="runs-more">${quietNote(entry.outcome)}</span>
      ${renderIssues(entry)}
    `;
  }
  const hidden = entry.changes.length - SHOWN_BADGES;
  return html`
    ${entry.changes.slice(0, SHOWN_BADGES).map(renderChangeBadge)}
    ${hidden > 0
      ? html`<span class="runs-more">+${hidden} more</span>`
      : nothing}
    ${renderIssues(entry)}
  `;
}

function renderChangeList(entry: TimelineEntry) {
  const hidden = entry.changes.slice(SHOWN_BADGES);
  if (!hidden.length) return nothing;
  return html`<div class="change-list">${hidden.map(renderChangeRow)}</div>`;
}

function renderActions(
  entry: TimelineEntry,
  isSignedIn: boolean,
  ocdid: string,
) {
  const isPending = entry.outcome === PENDING_OUTCOME;
  const reviewHref = isSignedIn
    ? reviewSessionUrl(jurisdictionOcdidToState(ocdid), entry.changeset_id)
    : LOGIN_PATH;

  return html`
    <div class="tl-actions">
      ${isPending
        ? html`<a class="btn-primary" href=${reviewHref}>
            ${isSignedIn
              ? html`Review <i class="fa-solid fa-arrow-right"></i>`
              : "Sign in to review"}
          </a>`
        : nothing}
      ${entry.change_url
        ? html`<a
            href=${entry.change_url}
            target="_blank"
            rel="noopener noreferrer"
          >
            <i class="fa-brands fa-github"></i> View change
          </a>`
        : nothing}
    </div>
  `;
}

// Everything civ-history-modal showed. Admin-gated: ids are debugging material, not content.
function renderIds(entry: TimelineEntry, isAdmin: boolean) {
  if (!isAdmin) return nothing;
  return html`
    <div class="tl-ids">
      <span>changeset ${entry.changeset_id}</span>
      ${entry.pipeline_run_status
        ? html`<span>${entry.pipeline_run_status}</span>`
        : nothing}
      ${pipelineRunDuration(entry)
        ? html`<span>${pipelineRunDuration(entry)}</span>`
        : nothing}
      <span>outcome ${entry.outcome}</span>
    </div>
  `;
}

type TimelineEntryProps = {
  entry: TimelineEntry;
  isAdmin: boolean;
  isSignedIn: boolean;
  canViewScrapePages: boolean;
  canViewProfiles: boolean;
  jurisdictionOcdid: string;
  // The newest entry starts open, as the demo's.
  openFirst: boolean;
};

function CivTimelineEntry({
  entry,
  isAdmin,
  isSignedIn,
  canViewScrapePages,
  canViewProfiles,
  jurisdictionOcdid,
  openFirst,
}: TimelineEntryProps) {
  const [isOpen, setIsOpen] = useState(openFirst);
  if (!entry) return html``;

  // Demoted, not hidden: a superseded run still happened, and hiding it makes the page lie
  // about what ran. Decision 3.
  const demoted = entry.outcome === SUPERSEDED_OUTCOME;

  const handleToggle = (e: Event) =>
    setIsOpen((e.currentTarget as HTMLDetailsElement).open);

  return html`
    <details
      class="tl-entry ${demoted ? "tl-entry--superseded" : ""}"
      ?open=${isOpen}
      @toggle=${handleToggle}
    >
      <summary class="tl-entry__summary">
        <span class="tl-entry__when"
          >${dateStringToFriendly(entry.created_at)}</span
        >
        <span class="tl-entry__kind"
          >${KIND_LABEL[entry.kind ?? "scrape"] ?? entry.kind}</span
        >
        <span class="tl-entry__pill">
          <span class="runs-pill runs-pill--${entry.outcome}">
            ${OUTCOME_LABEL[entry.outcome] ?? entry.outcome}
          </span>
        </span>
        <span class="tl-entry__changes">${renderSummaryChanges(entry)}</span>
        ${isSignedIn ? html`${renderPageCounts(entry)} ${renderCost(entry)}` : nothing}
        ${entry.resolved_by
          ? html`<span class="tl-entry__by"
              >by
              ${authorDisplayMode(false, canViewProfiles) === "link"
                ? html`<a href="/~${entry.resolved_by}">${entry.resolved_by}</a>`
                : entry.resolved_by}</span
            >`
          : nothing}
      </summary>
      <div class="tl-entry__body">
        ${renderChangeList(entry)} ${renderIssueDetails(entry)}
        ${isOpen && entry.pages_total && canViewScrapePages
          ? html`<civ-scrape-pages .changesetId=${entry.changeset_id}></civ-scrape-pages>`
          : nothing}
        ${renderActions(entry, isSignedIn, jurisdictionOcdid)}
        ${renderIds(entry, isAdmin)}
      </div>
    </details>
  `;
}

customElements.define(
  "civ-timeline-entry",
  component(CivTimelineEntry as any, { useShadowDOM: false }),
);
