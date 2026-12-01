// The month grid's pure parts: its weeks, each day's counts and shade, and the rail's months.
// Days are UTC dates, as the calendar API buckets them.

import { ChangesetOutcome } from "../../schemas/changeset-outcome.js";

export interface CalendarDay {
  state: string;
  day: string;
  published: number;
  to_review: number;
  dismissed: number;
  scrapes: number;
  imports: number;
}

export type DayCounts = Record<ChangesetOutcome, number>;

const DAY_MS = 86_400_000;
const WEEK = 7;
const EMPTY: DayCounts = { published: 0, to_review: 0, dismissed: 0 };

export const monthOf = (day: string) => day.slice(0, 7);

export const isoDay = (time: number) => new Date(time).toISOString().slice(0, 10);

// Monday first, padded with the days either side that complete its first and last weeks.
export function monthWeeks(month: string): string[][] {
  const first = new Date(`${month}-01T00:00:00Z`);
  const start = first.getTime() - ((first.getUTCDay() + 6) % WEEK) * DAY_MS;
  const weeks: string[][] = [];
  for (let time = start; monthOf(isoDay(time)) <= month; time += WEEK * DAY_MS) {
    weeks.push(Array.from({ length: WEEK }, (_, i) => isoDay(time + i * DAY_MS)));
  }
  return weeks;
}

const add = (a: DayCounts, b: DayCounts): DayCounts => ({
  published: a.published + b.published,
  to_review: a.to_review + b.to_review,
  dismissed: a.dismissed + b.dismissed,
});

// `state` null is every state.
export function countsByDay(days: CalendarDay[], state: string | null): Map<string, DayCounts> {
  const byDay = new Map<string, DayCounts>();
  for (const day of days) {
    if (state !== null && day.state !== state) continue;
    byDay.set(day.day, add(byDay.get(day.day) ?? EMPTY, day));
  }
  return byDay;
}

export const sumCounts = (counts: Iterable<DayCounts>): DayCounts =>
  [...counts].reduce(add, EMPTY);

export const totalOf = (counts: DayCounts) =>
  counts.published + counts.to_review + counts.dismissed;

// A day's shade grows with its volume up to a cap, so one huge import day cannot wash out the rest.
const SHADE_MIN_PERCENT = 6;
const SHADE_RANGE_PERCENT = 26;
const SHADE_CAP = 30;

export const shadePercent = (total: number) =>
  Math.round(SHADE_MIN_PERCENT + (Math.min(total, SHADE_CAP) / SHADE_CAP) * SHADE_RANGE_PERCENT);

// The year up to this month, then on to the month of the latest election coming up.
const RAIL_MONTHS_BACK = 11;

export function railMonths(today: string, electionDates: string[]): string[] {
  const current = monthOf(today);
  const latest = electionDates
    .map(monthOf)
    .reduce((last, month) => (month > last ? month : last), current);
  const [year, month] = current.split("-").map(Number);
  const months: string[] = [];
  for (let offset = -RAIL_MONTHS_BACK; ; offset++) {
    const key = new Date(Date.UTC(year, month - 1 + offset, 1)).toISOString().slice(0, 7);
    if (key > latest) break;
    months.push(key);
  }
  return months;
}

export const monthLabel = (month: string) =>
  new Date(`${month}-01T00:00:00Z`).toLocaleDateString(undefined, {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });

export const longDate = (day: string) =>
  new Date(`${day}T00:00:00Z`).toLocaleDateString(undefined, {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone: "UTC",
  });
