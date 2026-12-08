// Mirrors `schemas/memberships.py` `MembershipPeriod`: one period a person was listed in a post.
// Days are UTC "YYYY-MM-DD"; `start_date`/`end_date` are the source's own text.

// The query parameter the people and memberships reads take for a past day.
export const AS_OF_PARAM = "as_of";

export interface MembershipPeriod {
  id: string;
  person_id: string;
  person_name: string;
  post_id: string;
  post_label: string;
  organization_id: string;
  organization_name: string;
  jurisdiction_ocdid: string;
  role_label: string | null;
  label: string | null;
  start_date: string | null;
  end_date: string | null;
  opened_on: string;
  closed_on: string | null;
  source_labels: string[];
  source_urls: string[];
}
