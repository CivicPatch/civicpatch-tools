import { describe, expect, it } from "vitest";

import {
  describeFilled,
  holderCount,
  postsByOrganization,
  quotedUrls,
  siteOf,
} from "../pages/jurisdictions-page/governing-law/governing-law-model.js";
import { type GoverningLawPost } from "../schemas/governing-law.js";
import { type OrganizationGroup } from "../pages/jurisdictions-page/roster-organization-grouping.js";

const post = (organization: string, role: string, url = "https://law/1"): GoverningLawPost => ({
  role,
  label: role,
  organization_id: organization,
  maximum_memberships: 1,
  sources: [{ url, note: "quoted" }],
  extras: { selection_method: null },
});

const group = (id: string, name: string, roleIds: string[]): OrganizationGroup =>
  ({
    organization: { id, name, url: null, sort_order: 0, meta_is_default: false, posts: [] },
    cards: roleIds.map((roleId, index) => ({
      personId: `p${index}`,
      status: "unchanged",
      oldRecord: null,
      newRecord: { memberships: [{ post_id: "x", role_id: roleId, organization_id: id }] },
      surviving: [],
      issues: [],
    })),
  }) as unknown as OrganizationGroup;

describe("postsByOrganization", () => {
  it("groups in the law's order", () => {
    const grouped = postsByOrganization([
      post("Selectboard", "member"),
      post("Town Officers", "clerk"),
      post("Selectboard", "chair"),
    ]);
    expect(grouped.map((g) => [g.organization, g.posts.length])).toEqual([
      ["Selectboard", 2],
      ["Town Officers", 1],
    ]);
  });
});

describe("holderCount", () => {
  const groups = [group("org-1", "Selectboard", ["member", "member", "chair"])];

  it("counts the people holding the post's role in its organization", () => {
    expect(holderCount(post("Selectboard", "member"), groups)).toBe(2);
  });

  it("is zero for an organization the roster does not have", () => {
    expect(holderCount(post("Town Officers", "clerk"), groups)).toBe(0);
  });
});

describe("describeFilled", () => {
  it("says how many of how many", () => {
    expect(describeFilled(3, 3)).toEqual({ text: "3 of 3", short: false });
  });

  it("flags a post nobody holds", () => {
    expect(describeFilled(0, 1)).toEqual({ text: "nobody on the roster", short: true });
  });

  it("does not count a post the law gives no number as short", () => {
    expect(describeFilled(2, null)).toEqual({ text: "2 on the roster, law sets no number", short: false });
  });
});

describe("quotedUrls", () => {
  it("lists each quoted page once", () => {
    expect(quotedUrls([post("A", "r", "https://u/1"), post("B", "s", "https://u/1"), post("B", "t", "https://u/2")])).toEqual([
      "https://u/1",
      "https://u/2",
    ]);
  });
});

describe("siteOf", () => {
  it("shows a link's site without www", () => {
    expect(siteOf("https://www.codepublishing.com/CA/NevadaCity/#!/html/NevadaCity02.html")).toBe("codepublishing.com");
  });

  it("keeps text that is not a url as it is", () => {
    expect(siteOf("not a url")).toBe("not a url");
  });
});
