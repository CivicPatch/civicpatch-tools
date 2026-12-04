import { stateNameForCode } from "../../components/ocdid-utils.js";
import { percent } from "../roster-comparison-page/labels.js";
import type { DashboardState } from "../../components/progress-dashboard/dashboard-state.js";

// The Census Bureau's four regions, DC with the South as the bureau places it.
export const REGIONS = [
  { name: "west", codes: ["ak", "az", "ca", "co", "hi", "id", "mt", "nv", "nm", "or", "ut", "wa", "wy"] },
  { name: "midwest", codes: ["il", "in", "ia", "ks", "mi", "mn", "mo", "ne", "nd", "oh", "sd", "wi"] },
  {
    name: "south",
    codes: ["al", "ar", "de", "dc", "fl", "ga", "ky", "la", "md", "ms", "nc", "ok", "sc", "tn", "tx", "va", "wv"],
  },
  { name: "northeast", codes: ["ct", "me", "ma", "nh", "nj", "ny", "pa", "ri", "vt"] },
] as const;

export interface RegionState {
  code: string;
  name: string;
  known: number;
  localities: number;
  counties: number;
  fresh: number;
  stale: number;
  lastScraped: string | null;
}

export interface Region {
  name: string;
  states: RegionState[];
}

export function regionState(code: string, statesData: Record<string, DashboardState>): RegionState {
  const data = statesData[code]?.civicpatch;
  return {
    code,
    name: stateNameForCode(code),
    known: data?.localities.known ?? 0,
    localities: data?.municipalities.known ?? 0,
    counties: data?.counties.known ?? 0,
    fresh: data?.status_counts.fresh ?? 0,
    stale: data?.status_counts.stale ?? 0,
    lastScraped: data?.last_collected_at ?? null,
  };
}

export function regions(statesData: Record<string, DashboardState>): Region[] {
  return REGIONS.map((region) => ({
    name: region.name,
    states: region.codes
      .map((code) => regionState(code, statesData))
      .sort((a, b) => a.name.localeCompare(b.name)),
  }));
}

export const isTracked = (state: RegionState) => state.known > 0;

export const neverChecked = (state: RegionState) => state.known - state.fresh - state.stale;

export const checkedShare = (state: RegionState) => percent(state.fresh + state.stale, state.known);

export const lastScrapedLabel = (state: RegionState) =>
  state.lastScraped
    ? new Date(state.lastScraped).toLocaleDateString(undefined, {
        day: "numeric",
        month: "short",
        year: "numeric",
      })
    : "never";
