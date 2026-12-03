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
  source_page_ids: string[];
  collected_at: string;
  cost_usd: string | null;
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
