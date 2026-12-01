// The calendar's month, state and open day, kept in the URL so a view can be bookmarked.

import { CALENDAR_PATH } from "../../components/section-nav/index.js";
import { monthOf } from "./month-model.js";

export interface CalendarUrlParams {
  month: string;
  // null is every state.
  state: string | null;
  day: string | null;
}

const MONTH_PATTERN = /^\d{4}-(0[1-9]|1[0-2])$/;
const DAY_PATTERN = /^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$/;
const STATE_PATTERN = /^[a-z]{2}$/;

// `today` sets the default month. A day outside the month is dropped: it could not be open there.
export function parseCalendarParams(search: string, today: string): CalendarUrlParams {
  const params = new URLSearchParams(search);
  const month = params.get("month") ?? "";
  const state = params.get("state") ?? "";
  const day = params.get("day") ?? "";
  const shownMonth = MONTH_PATTERN.test(month) ? month : monthOf(today);
  return {
    month: shownMonth,
    state: STATE_PATTERN.test(state) ? state : null,
    day: DAY_PATTERN.test(day) && monthOf(day) === shownMonth ? day : null,
  };
}

export function calendarHref(params: CalendarUrlParams, today: string): string {
  const search = new URLSearchParams();
  if (params.month !== monthOf(today)) search.set("month", params.month);
  if (params.state !== null) search.set("state", params.state);
  if (params.day !== null) search.set("day", params.day);
  const serialized = search.toString();
  return serialized ? `${CALENDAR_PATH}?${serialized}` : CALENDAR_PATH;
}
