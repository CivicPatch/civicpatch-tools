// What the roster's date picker shows. The sidebar's change list is built from `changesSince`,
// so the two cannot disagree. Days are "YYYY-MM-DD" and compare as strings.

import type { MembershipPeriod } from "../../schemas/membership-period.js";

export interface ChangeCounts {
  added: number;
  left: number;
}

export interface RosterMark {
  day: string;
  summary: string;
}

export interface OrganizationChanges {
  organization_name: string;
  left: MembershipPeriod[];
  added: MembershipPeriod[];
}

export interface ChangeDay {
  day: string;
  organizations: OrganizationChanges[];
}

export interface EmptyPost {
  post_id: string;
  post_label: string;
  organization_id: string;
  next: MembershipPeriod | null;
}

export const TODAY_SUMMARY = "editable";
export const FIRST_CHECK_SUMMARY = "first check";

export function isListedOn(period: MembershipPeriod, day: string): boolean {
  if (period.opened_on > day) return false;
  return period.closed_on === null || period.closed_on > day;
}

/** The day of our earliest check, or null when nobody was ever listed here. */
export function firstCheck(periods: MembershipPeriod[]): string | null {
  let first: string | null = null;
  for (const period of periods) {
    if (first === null || period.opened_on < first) first = period.opened_on;
  }
  return first;
}

/** "3 added, 2 no longer listed", leaving out a count of nothing. */
export function countsText(counts: ChangeCounts): string {
  const parts: string[] = [];
  if (counts.added) parts.push(`${counts.added} added`);
  if (counts.left) parts.push(`${counts.left} no longer listed`);
  return parts.join(", ");
}

// Every day someone was added or dropped, newest first; the first check is where records start, not a change.
function changeDays(periods: MembershipPeriod[], today: string): string[] {
  const first = firstCheck(periods);
  const days = new Set<string>();
  for (const period of periods) {
    days.add(period.opened_on);
    if (period.closed_on !== null) days.add(period.closed_on);
  }
  const kept: string[] = [];
  for (const day of days) {
    if (day !== first && day <= today) kept.push(day);
  }
  kept.sort();
  kept.reverse();
  return kept;
}

const byPersonName = (a: MembershipPeriod, b: MembershipPeriod) => a.person_name.localeCompare(b.person_name);

function changesOnDay(periods: MembershipPeriod[], day: string): OrganizationChanges[] {
  const changed = periods.filter((period) => period.opened_on === day || period.closed_on === day);
  const names: string[] = [];
  for (const period of changed) {
    if (!names.includes(period.organization_name)) names.push(period.organization_name);
  }
  names.sort();
  return names.map((name) => {
    const inOrganization = changed.filter((period) => period.organization_name === name);
    return {
      organization_name: name,
      left: inOrganization.filter((period) => period.closed_on === day).sort(byPersonName),
      added: inOrganization.filter((period) => period.opened_on === day).sort(byPersonName),
    };
  });
}

/** Who left and who was added after `since` up to today, by day newest first, then organization. */
export function changesSince(periods: MembershipPeriod[], since: string, today: string): ChangeDay[] {
  const days: ChangeDay[] = [];
  for (const day of changeDays(periods, today)) {
    if (day > since) days.push({ day, organizations: changesOnDay(periods, day) });
  }
  return days;
}

export function totalCounts(days: ChangeDay[]): ChangeCounts {
  let added = 0;
  let left = 0;
  for (const day of days) {
    for (const entry of day.organizations) {
      added += entry.added.length;
      left += entry.left.length;
    }
  }
  return { added, left };
}

/** The sidebar list: today with its own changes, each change before it newest first, then the first check. */
export function rosterMarks(periods: MembershipPeriod[], today: string): RosterMark[] {
  const marks: RosterMark[] = [{ day: today, summary: TODAY_SUMMARY }];
  for (const day of changesSince(periods, "", today)) {
    const counts = countsText(totalCounts([day]));
    if (day.day === today) marks[0] = { day: today, summary: `${TODAY_SUMMARY}, ${counts}` };
    else marks.push({ day: day.day, summary: counts });
  }
  const first = firstCheck(periods);
  if (first !== null && first < today) marks.push({ day: first, summary: FIRST_CHECK_SUMMARY });
  return marks;
}

function nextHolder(periods: MembershipPeriod[], postId: string, day: string): MembershipPeriod | null {
  let next: MembershipPeriod | null = null;
  for (const period of periods) {
    if (period.post_id !== postId || period.opened_on <= day) continue;
    if (next === null || period.opened_on < next.opened_on) next = period;
  }
  return next;
}

/** Posts someone was ever listed in with nobody listed on `day`, each with who is listed next. */
export function emptyPosts(periods: MembershipPeriod[], day: string): EmptyPost[] {
  const held = new Set<string>();
  for (const period of periods) {
    if (isListedOn(period, day)) held.add(period.post_id);
  }
  const posts = new Map<string, EmptyPost>();
  for (const period of periods) {
    if (held.has(period.post_id) || posts.has(period.post_id)) continue;
    posts.set(period.post_id, {
      post_id: period.post_id,
      post_label: period.post_label,
      organization_id: period.organization_id,
      next: nextHolder(periods, period.post_id, day),
    });
  }
  return [...posts.values()];
}
