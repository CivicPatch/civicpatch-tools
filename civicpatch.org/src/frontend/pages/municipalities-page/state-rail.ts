import type { DashboardState } from "../../components/progress-dashboard/freshness-widget.js";
import type { SectionNavItem } from "../../components/section-nav/index.js";
import { stateLabelForCode } from "../../components/ocdid-utils.js";

export type DashboardStates = Record<string, DashboardState>;
export type PlaceLevel = "municipalities" | "counties";

const percent = (part: number, whole: number) => `${Math.round((part / whole) * 100)}%`;

// Every state with places at this level, by name, with the share ever scraped.
export function stateRailItems(
  states: DashboardStates,
  level: PlaceLevel,
  urlFor: (state: string) => string,
): SectionNavItem[] {
  return Object.entries(states)
    .map(([code, data]) => ({ code, tier: data.civicpatch[level] }))
    .filter(({ tier }) => tier.known > 0)
    .map(({ code, tier }) => ({
      label: stateLabelForCode(code),
      href: urlFor(code),
      count: percent(tier.status_counts.fresh + tier.status_counts.stale, tier.known),
    }))
    .sort((a, b) => a.label.localeCompare(b.label));
}
