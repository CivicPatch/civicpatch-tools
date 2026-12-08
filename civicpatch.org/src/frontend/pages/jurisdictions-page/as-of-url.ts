// The roster's date, kept in the URL (?as_of=YYYY-MM-DD) so a past view can be linked.

import { AS_OF_PARAM } from "../../schemas/membership-period.js";
import { isDay } from "../../utils/day-format.js";

/** A day before today, before the history has loaded to bound it; anything else, or nothing, is today. */
export function linkedAsOf(value: string, today: string): string {
  if (isDay(value) && value < today) return value;
  return today;
}

/** A day between our first check and today; anything else, or nothing, is today. */
export function clampAsOf(value: string, first: string | null, today: string): string {
  const day = linkedAsOf(value, today);
  if (day === today || first === null) return today;
  if (day < first) return first;
  return day;
}

/** Today's view carries no date, so the plain page link stays the editable one. */
export function asOfHref(pathname: string, day: string, today: string): string {
  if (day === today) return pathname;
  const query = new URLSearchParams({ [AS_OF_PARAM]: day });
  return `${pathname}?${query}`;
}
