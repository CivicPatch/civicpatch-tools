export interface Tier {
  known: number;
  status_counts: Record<string, number>;
}

export interface DashboardState {
  civicpatch: {
    cutoff: string | null;
    municipalities: Tier;
    counties: Tier;
  };
}
