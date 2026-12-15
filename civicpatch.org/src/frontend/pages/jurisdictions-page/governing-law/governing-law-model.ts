// The governing law pane's decisions: posts by organization, and how many people hold each. Pure.

import { personOf } from "../../../components/people/person-cards.js";
import { type HeldMembership } from "../../../components/posts-list/posts-model.js";
import { type GoverningLawPost } from "../../../schemas/governing-law.js";
import { type OrganizationGroup } from "../roster-organization-grouping.js";

export interface OrganizationPosts {
  organization: string;
  posts: GoverningLawPost[];
}

// In the law's order, one entry per organization the first time it is named.
export function postsByOrganization(posts: GoverningLawPost[]): OrganizationPosts[] {
  const groups: OrganizationPosts[] = [];
  for (const post of posts) {
    const existing = groups.find((group) => group.organization === post.organization_id);
    if (existing) existing.posts.push(post);
    else groups.push({ organization: post.organization_id, posts: [post] });
  }
  return groups;
}

// The roster's organizations carry the same names the law's posts are keyed by.
export function holderCount(post: GoverningLawPost, groups: OrganizationGroup[]): number {
  const group = groups.find((g) => g.organization.name === post.organization_id);
  if (!group) return 0;
  return group.cards.filter((card) => {
    const memberships: HeldMembership[] = personOf(card)?.memberships ?? [];
    return memberships.some(
      (membership) => membership.role_id === post.role && membership.organization_id === group.organization.id,
    );
  }).length;
}

export interface Filled {
  text: string;
  short: boolean;
}

// Constraint: red only when nobody holds the post: a post short of its maximum may be one the law caps, not fills.
export function heldLine(holders: number, maximum: number | null): Filled {
  const text = maximum === null ? `${holders} held, law sets no number` : `${holders} held of at most ${maximum}`;
  return { text, short: holders === 0 };
}

export const quotesLabel = (count: number): string => (count === 1 ? "1 quote" : `${count} quotes`);

// A source link shows its site; the whole url wraps mid-word in the narrow column.
export function siteOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

// The law pages the posts were quoted from, each once.
export function quotedUrls(posts: GoverningLawPost[]): string[] {
  return [...new Set(posts.flatMap((post) => post.sources.map((source) => source.url)))];
}
