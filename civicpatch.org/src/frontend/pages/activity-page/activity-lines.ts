import { html, nothing } from "lit-html";
import { FIELD_SCHEMA } from "../../components/fields/field-schema.js";
import { jurisdictionOcdidToPath } from "../../components/ocdid-utils.js";
import { activityRow, type ActivityRowTone } from "../../components/activity-row/activity-row.js";
import { pane } from "../../components/panel/pane.js";
import { authorDisplayMode } from "../home-page/recent-activity.js";
import type { ActivityEntry, ActivityLine } from "../../schemas/activity-line.js";
import { groupByDay, timeOfDay } from "./activity-days.js";

// The author role whose changes are unreviewed. The system user has it too, but is no new account.
const QUARANTINED_ROLE = "default";

// The editor's own label, so the feed says "Post" where the editor said "Post". Falls back to
// the key for anything the schema does not name — a field can be logged without being editable.
const fieldLabel = (key: string) =>
  FIELD_SCHEMA.find((field) => field.key === key)?.label ?? key;

// The fields an entry changed, by the editor's own names; the values stay on the jurisdiction page.
function fieldNames(entry: ActivityEntry): string {
  return (entry.changes?.fields ?? []).map((f) => fieldLabel(f.field).toLowerCase()).join(", ");
}

// A publish's rows, closed until asked for: each with its own field diff.
function renderFold(line: ActivityLine) {
  if (!line.entries.length) return nothing;
  return html`<details class="activity-lines__fold">
    <summary>${line.entries.length} ${line.entries.length === 1 ? "change" : "changes"}</summary>
    <ul>
      ${line.entries.map(
        (entry) => html`<li>
          ${entry.summary}
          ${fieldNames(entry) ? html`<span class="activity-lines__meta">${fieldNames(entry)}</span>` : nothing}
        </li>`,
      )}
    </ul>
  </details>`;
}

// A run's span, or the scrape a publish came from.
function meta(line: ActivityLine): string {
  if (line.from_run_at) return `from the scrape at ${timeOfDay(line.from_run_at)}`;
  if (line.ended_at && line.ended_at !== line.started_at) {
    return `${timeOfDay(line.started_at)} to ${timeOfDay(line.ended_at)}`;
  }
  return "";
}

function renderWho(line: ActivityLine, canViewProfiles: boolean) {
  const mode = authorDisplayMode(line.is_system, canViewProfiles);
  if (mode === "none") return html`system`;
  if (mode === "link") return html`<a href="/~${line.author_name}">${line.author_name}</a>`;
  return html`${line.author_name}`;
}

function renderLine(line: ActivityLine, canViewProfiles: boolean) {
  const tones: ActivityRowTone[] = [];
  if (line.is_system) tones.push("system");
  if (!line.is_system && line.author_role === QUARANTINED_ROLE) tones.push("quarantined");
  return activityRow({
    at: timeOfDay(line.started_at),
    lead: [renderWho(line, canViewProfiles)],
    what: html`<span class="activity-lines__kind">${line.kind}</span>
      ${line.jurisdiction_path
        ? html`<a href="/${jurisdictionOcdidToPath(line.jurisdiction_path)}">${line.jurisdiction_name}</a>`
        : (line.jurisdiction_name ?? "")}
      ${line.summary} <span class="activity-lines__meta">${meta(line)}</span>`,
    trail: [
      line.pull_request_url
        ? html`<a href=${line.pull_request_url} target="_blank" rel="noopener">commit</a>`
        : html``,
    ],
    detail: line.entries.length ? renderFold(line) : nothing,
    tones,
  });
}

/** The lines under a heading per day; `now` decides which day is today. */
export function renderActivityLines(lines: ActivityLine[], canViewProfiles: boolean, now: Date) {
  if (!lines.length) return html`<p class="activity-page__empty">Nothing here.</p>`;
  return groupByDay(lines, now).map((day) =>
    pane(
      html`<b>${day.label}</b>`,
      null,
      html`<div class="activity-row-list">${day.lines.map((line) => renderLine(line, canViewProfiles))}</div>`,
    ),
  );
}
