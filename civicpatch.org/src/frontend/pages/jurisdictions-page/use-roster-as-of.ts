// The roster's date: read from the URL, bounded by the jurisdiction's history once it loads.

import { useState } from "haunted";
import { fetchMembershipHistory } from "../../api.js";
import { useAsyncData } from "../../hooks/use-async-data.js";
import { AS_OF_PARAM, type MembershipPeriod } from "../../schemas/membership-period.js";
import { utcDay } from "../../utils/day-format.js";
import { asOfHref, clampAsOf, linkedAsOf } from "./as-of-url.js";
import { firstCheck } from "./roster-history-model.js";

const NO_PERIODS: MembershipPeriod[] = [];

export interface RosterAsOf {
  today: string;
  asOf: string;
  isPast: boolean;
  periods: MembershipPeriod[];
  first: string | null;
  pickDay: (day: string) => void;
}

export function useRosterAsOf(jurisdictionOcdid: string): RosterAsOf {
  const today = utcDay(new Date());
  const [requestedDay, setRequestedDay] = useState<string>(
    () => new URLSearchParams(window.location.search).get(AS_OF_PARAM) ?? "",
  );
  const { data: loadedPeriods } = useAsyncData<MembershipPeriod[]>(
    async () => (await fetchMembershipHistory(jurisdictionOcdid)).data.memberships,
    [jurisdictionOcdid],
  );
  const periods = loadedPeriods ?? NO_PERIODS;
  const first = firstCheck(periods);
  let asOf = clampAsOf(requestedDay, first, today);
  if (loadedPeriods === null) asOf = linkedAsOf(requestedDay, today);

  const pickDay = (day: string) => {
    const picked = clampAsOf(day, first, today);
    setRequestedDay(picked);
    window.history.replaceState({}, "", asOfHref(window.location.pathname, picked, today));
  };
  return { today, asOf, isPast: asOf < today, periods, first, pickDay };
}
