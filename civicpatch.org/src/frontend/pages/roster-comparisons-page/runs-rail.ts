// Runs in the rail, as the demo's: each run's state and date, with the share of people matched.

import type { TemplateResult } from "lit-html";
import { SectionNavGroup, CURRENT_ITEM } from "../../components/section-nav/index.js";
import { percent } from "../roster-comparison-page/labels.js";
import { OUTCOMES, type RosterComparisonListItem } from "../roster-comparison-page/types.js";

export function matchedShare(run: RosterComparisonListItem): string {
  const outcomes = run.rates.outcomes;
  const people = OUTCOMES.reduce((sum, outcome) => sum + outcomes[outcome], 0);
  return percent(outcomes.matched, people);
}

// `currentHref` is the open run's page, or "" on the list.
export function runsRailGroup(runs: RosterComparisonListItem[], currentHref: string): TemplateResult {
  return SectionNavGroup(
    "runs",
    runs.map((run) => ({
      label: `${run.state.toUpperCase()} ${run.started_at.slice(0, 10)}`,
      href: run.page_url,
      count: matchedShare(run),
    })),
    currentHref,
    CURRENT_ITEM,
  );
}
