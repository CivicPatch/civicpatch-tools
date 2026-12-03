// Mirrors ActivityKind, ActivityWho, ActivityEntry and ActivityLine in schemas/activity.py.

export const ActivityKind = Object.freeze({
  PUBLISHES: "publishes",
  EDITS: "edits",
  SCRAPES: "scrapes",
  POSTS: "posts",
  CONFIG: "config",
  IMPORTS: "imports",
});

export type ActivityKindKey = (typeof ActivityKind)[keyof typeof ActivityKind];

export const ACTIVITY_KINDS: ActivityKindKey[] = Object.values(ActivityKind);

export const ActivityWho = Object.freeze({
  EVERYONE: "everyone",
  PEOPLE: "people",
  SYSTEM: "system",
  QUARANTINED: "quarantined",
});

export type ActivityWhoKey = (typeof ActivityWho)[keyof typeof ActivityWho];

export const ACTIVITY_WHO: ActivityWhoKey[] = Object.values(ActivityWho);

// What each rail pick would show.
export interface ActivityLineCounts {
  who: Record<ActivityWhoKey, number>;
  kinds: Record<ActivityKindKey, number>;
}

// A row a line folds: the people and posts under a publish.
export interface ActivityEntry {
  id: string;
  type: string;
  summary: string;
  created_at: string;
  changes: { fields?: { field: string; before: unknown; after: unknown }[] } | null;
}

export interface ActivityLine {
  id: string;
  kind: ActivityKindKey;
  summary: string;
  jurisdiction_ocdid: string | null;
  jurisdiction_name: string | null;
  jurisdiction_path: string | null;
  author_name: string | null;
  author_role: string | null;
  is_system: boolean;
  started_at: string;
  ended_at: string | null;
  pull_request_url: string | null;
  from_run_at: string | null;
  entries: ActivityEntry[];
}
