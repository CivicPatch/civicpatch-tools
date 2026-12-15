// Mirrors GoverningLawOrganizations in shared/schemas.py and the laws pipelines 1 and 2 read: the
// posts pipeline 2 read out of a jurisdiction's laws.

// Mirrors TriedReason in shared/utils/run_reports.py: why pipeline 1 read nothing from a url it tried.
export const TriedReason = {
  REFUSED: "refused",
  CHALLENGED: "challenged",
  DISALLOWED_BY_ROBOTS: "disallowed_by_robots",
  OFF_LIMITS: "off_limits",
  FAILED: "failed",
  NOT_THE_TARGET: "not_the_target",
  SITE_CRAWLED: "site_crawled",
  PARTS_UNPICKED: "parts_unpicked",
} as const;
export type TriedReason = (typeof TriedReason)[keyof typeof TriedReason];

export const TRIED_REASON_LABEL: Record<TriedReason, string> = {
  [TriedReason.REFUSED]: "refused us",
  [TriedReason.CHALLENGED]: "bot challenge",
  [TriedReason.DISALLOWED_BY_ROBOTS]: "robots.txt disallows",
  [TriedReason.OFF_LIMITS]: "not a public web address",
  [TriedReason.FAILED]: "fetch failed",
  [TriedReason.NOT_THE_TARGET]: "read, not what was sought",
  [TriedReason.SITE_CRAWLED]: "site crawled, nothing found",
  [TriedReason.PARTS_UNPICKED]: "parts unclear",
};

export interface TriedUrl {
  url: string;
  reason: TriedReason;
}

export const SelectionMethod = {
  ELECTED_BY_VOTERS: "elected_by_voters",
  ELECTED_BY_MEMBERS: "elected_by_members",
  APPOINTED: "appointed",
} as const;
export type SelectionMethod = (typeof SelectionMethod)[keyof typeof SelectionMethod];

export const SELECTION_METHOD_LABEL: Record<SelectionMethod, string> = {
  [SelectionMethod.ELECTED_BY_VOTERS]: "elected",
  [SelectionMethod.ELECTED_BY_MEMBERS]: "elected by members",
  [SelectionMethod.APPOINTED]: "appointed",
};

// Mirrors shared.schemas.LawKind.
export type LawKind = "constitution" | "statute" | "charter" | "code" | "optional_plan" | "ballot_measure";

export const LAW_KIND_LABEL: Record<LawKind, string> = {
  constitution: "Constitution",
  statute: "Statute",
  charter: "Charter",
  code: "Code library",
  optional_plan: "Optional plan",
  ballot_measure: "Ballot measures",
};

export const LAW_KINDS = Object.keys(LAW_KIND_LABEL) as LawKind[];

// Mirrors shared.schemas.Law: a law's table of contents. A field with no value is absent: issue data is
// stored without nulls.
export interface Law {
  kind: LawKind;
  url: string;
  name?: string;
  citation?: string;
  source_url?: string;
}

export interface GoverningLawSource {
  url: string;
  // The quote, word for word from the law's text.
  note: string;
}

export interface GoverningLawPost {
  role: string;
  label: string;
  // The organization's name, as config derives it.
  organization_id: string;
  maximum_memberships: number | null;
  sources: GoverningLawSource[];
  extras: { selection_method: SelectionMethod | null };
}

// Contract: mirrors schemas.jurisdictions.GovernmentFormSummary: a form with its display name.
export interface GovernmentFormSummary {
  value: string;
  name: string;
  description: string;
}

export interface GoverningLawOrganizations {
  posts: GoverningLawPost[];
}

// Mirrors schemas.laws.SavedLaw as the page's JSON carries it: a field with no value is null.
export interface SavedLaw {
  id: string;
  jurisdiction_ocdid: string;
  kind: LawKind;
  url: string;
  name: string | null;
  citation: string | null;
  source_url: string | null;
  added_by_user_id: string | null;
  pipeline_run_id: string | null;
  part_of_law_id: string | null;
}

// Mirrors schemas.laws.LawRead: what the place's pipeline 1 runs made of one law.
export interface LawRead {
  law_id: string;
  last_read_at: string | null;
  parts: number;
  failure: TriedReason | null;
  // The place's pipeline 1 runs in a row that filed a miss, this law's link among the misses; 0 when none.
  failing_runs: number;
}
