import type { DashboardState } from "../../components/progress-dashboard/dashboard-state.js";

export function sortedRows(statesData: Record<string, DashboardState>) {
  return Object.entries(statesData)
    .map(([code, data]) => {
      const { known } = data.civicpatch.localities;
      const { fresh, stale } = data.civicpatch.status_counts;
      return { code, known, fresh, stale, needsReview: data.civicpatch.needs_review };
    })
    .filter((row) => row.known > 0)
    .sort((a, b) => b.needsReview - a.needsReview);
}
