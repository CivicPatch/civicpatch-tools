// Breadcrumb, name and summary; and, for the rail, the scrape status and the page's actions.
//
// Pure render — every piece of state arrives as a prop, and the one action the
// header owns (re-scrape) is a callback the page supplies.

import { html, nothing, type TemplateResult } from "lit-html";
import { dateStringToFriendly } from "../../utils/date-utils.js";
import { jurisdictionOcdidToState, stateLabelForCode } from "../../components/ocdid-utils.js";
import { IN_PROGRESS_ANCHOR } from "./activity/activity-routes.js";
import { municipalitiesUrl } from "../municipalities-page/municipalities-routes.js";
import { statusChip } from "../../components/status-chip/status-chip.js";

// Mirrors FRESH_SINCE_SQL in database/jurisdictions.py, which is what actually decides
// whether a jurisdiction is offered up for re-scraping. Two copies of one number: if the
// server's window moves, this label goes on disagreeing with the scheduler until it follows.
const FRESH_DAYS = 90;

// Four states, not two. "Scraped" collapsed three of them into one word: a place with no site
// to scrape, a place with a site but nothing collected, and a place whose roster is years old
// all read the same.
const STATUS = Object.freeze({
  UP_TO_DATE: { key: "fresh" },
  STALE: { key: "stale" },
  NO_DATA: { key: "gap" },
  UNTRACKED: { key: "untracked" },
});

const daysSince = (iso: string) =>
  (Date.now() - new Date(iso).getTime()) / 86_400_000;

// An inactive jurisdiction never reaches this page — `get_jurisdiction` filters on it and the
// route 404s — so untracked here means the one remaining case: no site to scrape.
function statusOf(hasUrl: boolean, isScraped: boolean, publishedAt?: string | null) {
  if (!hasUrl) return STATUS.UNTRACKED;
  if (!isScraped) return STATUS.NO_DATA;
  if (!publishedAt || daysSince(publishedAt) > FRESH_DAYS) return STATUS.STALE;
  return STATUS.UP_TO_DATE;
}

export interface JurisdictionHeaderProps {
  name: string;
  ocdid: string;
  lede: string | typeof nothing;
  status: TemplateResult | typeof nothing;
  // "2 dec 2024" on a past date, after the name; null on today's.
  pastDayLabel: string | null;
  dateControl: TemplateResult | typeof nothing;
}

export interface JurisdictionStatusProps {
  isScraped: boolean;
  hasUrl: boolean;
  publishedAt?: string | null;
  activityHref: string;
  isRunInProgress: boolean;
}

export interface JurisdictionActionsProps {
  name: string;
  ocdid: string;
  canStartScrape: boolean;
  isScrapeBlocked: boolean;
  isRunInProgress: boolean;
  onScrapeClick: () => void;
  canManageOrganizations: boolean;
  onManageOrganizationsClick: () => void;
  canEdit: boolean;
  isEditing: boolean;
  isRosterDirty: boolean;
  onEditClick: () => void;
}

function issueUrl(name: string, ocdid: string) {
  const title = encodeURIComponent(`[Jurisdiction issue] ${name}`);
  const body = encodeURIComponent(
    `**Jurisdiction:** ${name}\n**OCD ID:** ${ocdid}\n\n**Issue type** (check all that apply):\n- [ ] Wrong website\n- [ ] Stale or incorrect data\n- [ ] Other\n\n**Description:**\n`,
  );
  return `https://github.com/CivicPatch/open-data/issues/new?template=jurisdiction_issue.md&title=${title}&body=${body}&labels=data-quality`;
}

function renderBreadcrumb(name: string, ocdid: string) {
  const state = jurisdictionOcdidToState(ocdid);
  if (!state) return nothing;
  return html`
    <nav class="breadcrumb" aria-label="Breadcrumb">
      <a href="${municipalitiesUrl(state)}">${stateLabelForCode(state)}</a>
      <span aria-hidden="true">/</span>
      <span aria-current="page">${name}</span>
    </nav>
  `;
}

export function renderJurisdictionHeader({
  name,
  ocdid,
  lede,
  status,
  pastDayLabel,
  dateControl,
}: JurisdictionHeaderProps) {
  return html`<div class="jurisdiction-page__hero">
    ${renderBreadcrumb(name, ocdid)}
    <h1 class="jurisdiction-page__h1">
      ${name}${pastDayLabel ? html`<span class="jurisdiction-page__h1-day"> on ${pastDayLabel}</span>` : nothing}
    </h1>
    ${dateControl}
    ${status}
    ${lede === nothing ? nothing : html`<p class="jurisdiction-page__lede">${lede}</p>`}
  </div>`;
}

// One line under the title: how fresh the roster is, when it was published, and a running scrape.
export function renderJurisdictionStatus(props: JurisdictionStatusProps) {
  const { isScraped, hasUrl, publishedAt, activityHref, isRunInProgress } = props;
  const status = statusOf(hasUrl, isScraped, publishedAt);
  return html`<p class="jurisdiction-page__status">
    ${statusChip(status.key)}${publishedAt
      ? html`<span class="jurisdiction-page__status-date">published ${dateStringToFriendly(publishedAt)}</span>`
      : nothing}
    ${isRunInProgress
      ? html`<a class="jurisdiction-status" href="${activityHref}#${IN_PROGRESS_ANCHOR}"
          ><civ-status-badge
            label="Scrape running"
            bg="var(--badge-info-fill)"
            color="var(--badge-info-ink)"
          ></civ-status-badge
        ></a>`
      : nothing}
  </p>`;
}

// The rail's actions as a list of accent links, each led by its icon.
export function renderJurisdictionActions(props: JurisdictionActionsProps) {
  const {
    name,
    ocdid,
    canStartScrape,
    isScrapeBlocked,
    isRunInProgress,
    onScrapeClick,
    canManageOrganizations,
    onManageOrganizationsClick,
    canEdit,
    isEditing,
    isRosterDirty,
    onEditClick,
  } = props;
  const isLeaveBlocked = isEditing && isRosterDirty;

  return html`<ul class="rail-actions">
    ${canEdit
      ? html`<li>
          <button
            class="rail-action"
            ?disabled=${isLeaveBlocked}
            title=${isLeaveBlocked ? "Publish or discard the roster's changes first" : ""}
            @click=${onEditClick}
            ><i class="fa-solid ${isEditing ? "fa-check" : "fa-pen-to-square"}" aria-hidden="true"></i
            ><span>${isEditing ? "done editing" : "edit"}</span></button
          >
        </li>`
      : nothing}
    ${canManageOrganizations
      ? html`<li>
          <button class="rail-action" @click=${onManageOrganizationsClick}
            ><i class="fa-solid fa-sitemap" aria-hidden="true"></i><span>manage organizations</span></button
          >
        </li>`
      : nothing}
    ${name && ocdid
      ? html`<li>
          <a class="rail-action" href=${issueUrl(name, ocdid)} target="_blank" rel="noopener noreferrer"
            ><i class="fa-solid fa-flag" aria-hidden="true"></i><span>report an issue</span></a
          >
        </li>`
      : nothing}
    ${canStartScrape
      ? html`<li>
          <button
            class="rail-action"
            ?disabled=${isRunInProgress || isScrapeBlocked}
            @click=${onScrapeClick}
            ><i class="fa-solid fa-rotate ${isRunInProgress ? "fa-spin" : ""}" aria-hidden="true"></i
            ><span>${isRunInProgress ? "scraping…" : "re-scrape"}</span></button
          >
        </li>`
      : nothing}
  </ul>`;
}
