import type { ActivityLine } from "../../schemas/activity-line.js";

export interface ActivityDay {
  label: string;
  lines: ActivityLine[];
}

// A line belongs to the day it ended, as the feed is ordered by each line's latest time.
const lineTime = (line: ActivityLine) => new Date(line.ended_at ?? line.started_at);

const dayKey = (date: Date) => date.toDateString();

/** "today, 2 dec" for today, "sun, 23 nov" for any other day; lowercase, as the app's labels. */
export function dayLabel(date: Date, now: Date): string {
  const dayMonth = date.toLocaleDateString("en-GB", { day: "numeric", month: "short" }).toLowerCase();
  if (dayKey(date) === dayKey(now)) return `today, ${dayMonth}`;
  const weekday = date.toLocaleDateString("en-GB", { weekday: "short" }).toLowerCase();
  return `${weekday}, ${dayMonth}`;
}

/** "5:12 pm": the time of day, the date being the heading above it. */
export function timeOfDay(iso: string): string {
  return new Date(iso).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }).toLowerCase();
}

/** Lines in their given order, cut into a run of days. */
export function groupByDay(lines: ActivityLine[], now: Date): ActivityDay[] {
  const days: ActivityDay[] = [];
  for (const line of lines) {
    const label = dayLabel(lineTime(line), now);
    const last = days[days.length - 1];
    if (last && last.label === label) last.lines.push(line);
    else days.push({ label, lines: [line] });
  }
  return days;
}
