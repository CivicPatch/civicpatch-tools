// Membership days are UTC days, "YYYY-MM-DD"; the server casts them the same way.

export const DAY_PATTERN = /^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$/;
const MONTH_PATTERN = /^\d{4}-(0[1-9]|1[0-2])$/;
const PART_ORDER: Intl.DateTimeFormatPartTypes[] = ["day", "month", "year"];

export const isDay = (value: string | null): value is string => value !== null && DAY_PATTERN.test(value);

export function utcDay(moment: Date): string {
  return moment.toISOString().slice(0, 10);
}

function formatParts(date: Date, options: Intl.DateTimeFormatOptions): string {
  // en-US parts, not en-GB's string: en-GB shortens September to "sept".
  const parts = new Intl.DateTimeFormat("en-US", { ...options, timeZone: "UTC" }).formatToParts(date);
  const words: string[] = [];
  for (const type of PART_ORDER) {
    const part = parts.find((entry) => entry.type === type);
    if (part) words.push(part.value);
  }
  return words.join(" ").toLowerCase();
}

/** "2 dec 2024" for "2024-12-02", "jan 2024" for "2024-01"; any other text is the source's own, shown as is. */
export function formatDay(day: string): string {
  if (DAY_PATTERN.test(day)) {
    return formatParts(new Date(`${day}T00:00:00Z`), { day: "numeric", month: "short", year: "numeric" });
  }
  if (MONTH_PATTERN.test(day)) {
    return formatParts(new Date(`${day}-01T00:00:00Z`), { month: "short", year: "numeric" });
  }
  return day;
}

/** "4 jan 2021 to 6 jan 2025", "from 5 nov 2024" with no end, "until 6 jan 2025" with no start. */
export function formatDayRange(start: string | null, end: string | null): string {
  if (start !== null && end !== null) return `${formatDay(start)} to ${formatDay(end)}`;
  if (start !== null) return `from ${formatDay(start)}`;
  if (end !== null) return `until ${formatDay(end)}`;
  return "";
}
