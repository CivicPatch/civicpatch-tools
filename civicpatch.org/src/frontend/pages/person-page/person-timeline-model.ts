// The person page's timeline and organization sections, from that person's periods.
// Days are "YYYY-MM-DD"; a term day the source wrote some other way cannot be placed on the axis.

import type { MembershipPeriod } from "../../schemas/membership-period.js";
import { formatDay, formatDayRange, isDay } from "../../utils/day-format.js";

export interface Span {
  left: string;
  width: string;
}

export interface TimelineYear {
  label: string;
  left: string;
}

export interface TimelineRow {
  period: MembershipPeriod;
  seen: Span;
  term: Span | null;
}

export interface Timeline {
  years: TimelineYear[];
  rows: TimelineRow[];
  aria_label: string;
}

export interface OrganizationMemberships {
  organization_name: string;
  memberships: MembershipPeriod[];
}

export const TERM_NOT_STATED = "not stated";

// A day-long bar is otherwise too thin to see.
const MIN_WIDTH_PERCENT = 0.6;

const time = (day: string) => Date.parse(`${day}T00:00:00Z`);

/** The post's role, then the membership's own label. */
export function roleAndLabel(period: MembershipPeriod): string {
  return [period.role_label, period.label].filter(Boolean).join(", ");
}

export function termText(period: MembershipPeriod): string {
  if (period.start_date === null && period.end_date === null) return TERM_NOT_STATED;
  return formatDayRange(period.start_date, period.end_date);
}

export function onWebsiteFrom(period: MembershipPeriod, firstCheck: string | null): string {
  if (period.opened_on === firstCheck) return `${formatDay(period.opened_on)} (first check)`;
  return formatDay(period.opened_on);
}

function earliestDay(periods: MembershipPeriod[]): string {
  let earliest = periods[0].opened_on;
  for (const period of periods) {
    if (period.opened_on < earliest) earliest = period.opened_on;
    if (isDay(period.start_date) && period.start_date < earliest) earliest = period.start_date;
  }
  return earliest;
}

function spokenPeriod(period: MembershipPeriod): string {
  const seen = period.closed_on === null ? `from ${formatDay(period.opened_on)}` : formatDayRange(period.opened_on, period.closed_on);
  const term = termText(period) === TERM_NOT_STATED ? "" : `, term of office ${termText(period)}`;
  return `${period.post_label}, ${period.organization_name}: on the website ${seen}${term}`;
}

/** The axis runs from the earliest day, seen or term, to the start of the year after today. */
export function buildTimeline(periods: MembershipPeriod[], today: string): Timeline {
  const firstYear = Number(earliestDay(periods).slice(0, 4));
  const lastYear = Number(today.slice(0, 4)) + 1;
  const start = time(`${firstYear}-01-01`);
  const end = time(`${lastYear}-01-01`);
  const percent = (day: string) => ((time(day) - start) / (end - start)) * 100;
  const span = (from: string, to: string): Span => ({
    left: `${percent(from).toFixed(2)}%`,
    width: `${Math.max(MIN_WIDTH_PERCENT, percent(to) - percent(from)).toFixed(2)}%`,
  });

  const years: TimelineYear[] = [];
  for (let year = firstYear; year <= lastYear; year += 1) {
    years.push({ label: String(year), left: `${percent(`${year}-01-01`).toFixed(2)}%` });
  }
  const rows = periods.map((period) => ({
    period,
    seen: span(period.opened_on, period.closed_on ?? today),
    term: isDay(period.start_date) ? span(period.start_date, isDay(period.end_date) ? period.end_date : today) : null,
  }));
  return { years, rows, aria_label: periods.map(spokenPeriod).join("; ") };
}

const newestFirst = (a: MembershipPeriod, b: MembershipPeriod) => b.opened_on.localeCompare(a.opened_on);

/** One section per organization, those with an ongoing membership first; memberships newest first. */
export function byOrganization(periods: MembershipPeriod[]): OrganizationMemberships[] {
  const names: string[] = [];
  for (const period of periods) {
    if (!names.includes(period.organization_name)) names.push(period.organization_name);
  }
  const ongoing: OrganizationMemberships[] = [];
  const ended: OrganizationMemberships[] = [];
  for (const name of names) {
    const memberships = periods.filter((period) => period.organization_name === name).sort(newestFirst);
    const section = { organization_name: name, memberships };
    if (memberships.some((period) => period.closed_on === null)) ongoing.push(section);
    else ended.push(section);
  }
  return [...ongoing, ...ended];
}
