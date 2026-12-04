export interface Tier {
  known: number;
  status_counts: Record<string, number>;
}

interface StatusCounts {
  fresh: number;
  stale: number;
}

export interface DashboardState {
  civicpatch: {
    cutoff: string | null;
    last_collected_at: string | null;
    localities: { known: number };
    status_counts: StatusCounts;
    needs_review: number;
    municipalities: Tier;
    counties: Tier;
  };
}
