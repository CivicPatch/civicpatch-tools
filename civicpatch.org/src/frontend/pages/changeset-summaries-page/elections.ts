// Upcoming election dates: a hand-maintained YAML file for now (GET /api/v1/elections), not
// synced from anywhere yet. The month grid marks each on its day.

export interface Election {
  date: string;
  state: string;
  title: string;
  note: string | null;
}
