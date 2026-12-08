// Mirrors GoverningLaw and GoverningLawOrganizations in shared/schemas.py: what pipeline 1 found
// governs a jurisdiction, and the posts pipeline 2 read out of it.

export const GoverningLawKind = {
  CHARTER: "charter",
  GENERAL_LAW: "general_law",
  NONE_FOUND: "none_found",
} as const;
export type GoverningLawKind = (typeof GoverningLawKind)[keyof typeof GoverningLawKind];

export const GOVERNING_LAW_KIND_LABEL: Record<GoverningLawKind, string> = {
  [GoverningLawKind.CHARTER]: "Charter",
  [GoverningLawKind.GENERAL_LAW]: "General law",
  [GoverningLawKind.NONE_FOUND]: "No governing law found",
};

export const FoundBy = {
  STATE_INDEX: "state_index",
  SEARCH: "search",
  CLASSIFICATION: "classification",
  MAINTAINER: "maintainer",
} as const;
export type FoundBy = (typeof FoundBy)[keyof typeof FoundBy];

export const FOUND_BY_LABEL: Record<FoundBy, string> = {
  [FoundBy.STATE_INDEX]: "the state's own list",
  [FoundBy.SEARCH]: "a search, then checked",
  [FoundBy.CLASSIFICATION]: "its classification",
  [FoundBy.MAINTAINER]: "set by hand",
};

// Mirrors TriedReason in shared/utils/run_reports.py: why pipeline 1 read nothing from a url it tried.
export const TriedReason = {
  REFUSED: "refused",
  CHALLENGED: "challenged",
  DISALLOWED_BY_ROBOTS: "disallowed_by_robots",
  OFF_LIMITS: "off_limits",
  FAILED: "failed",
  NOT_THE_TARGET: "not_the_target",
  SITE_CRAWLED: "site_crawled",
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

export interface GoverningLaw {
  kind: GoverningLawKind;
  classification: string | null;
  found_by: FoundBy;
  law_version_ids: string[];
  collected_at: string;
  cost_usd: string | null;
}

// Mirrors shared.schemas.LawKind.
export type LawKind = "constitution" | "statute" | "charter" | "code" | "chosen_form" | "ballot_choice";

export const LAW_KIND_LABEL: Record<LawKind, string> = {
  constitution: "Constitution",
  statute: "Statute",
  charter: "Charter",
  code: "Code library",
  chosen_form: "Chosen form",
  ballot_choice: "Ballot choice",
};

export const LAW_KINDS = Object.keys(LAW_KIND_LABEL) as LawKind[];

// Mirrors shared.schemas.Law: where a place's law is, and the list that says so. A field with no value is
// absent: issue data is stored without nulls.
export interface Law {
  kind: LawKind;
  url?: string;
  listed_by?: string;
  listed_by_url?: string;
  as_of?: string;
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

export interface GoverningLawOrganizations {
  posts: GoverningLawPost[];
}

// Mirrors schemas.laws.SavedLaw as the page's JSON carries it: a field with no value is null.
export interface SavedLaw {
  id: string;
  jurisdiction_ocdid: string;
  kind: LawKind;
  url: string | null;
  listed_by: string | null;
  listed_by_url: string | null;
  as_of: string | null;
  added_by_user_id: string | null;
}

// Mirrors schemas.laws.LawChange: what a person sets on a law.
export interface LawChange {
  kind: LawKind;
  url: string | null;
}
