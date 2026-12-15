import { describe, expect, it } from "vitest";

import {
  heldLine,
  holderCount,
  quotesLabel,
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

describe("heldLine", () => {
  it("says how many hold it of the law's most", () => {
    expect(heldLine(3, 15)).toEqual({ text: "3 held of at most 15", short: false });
  });

  it("flags only a post nobody holds", () => {
    expect(heldLine(0, 1)).toEqual({ text: "0 held of at most 1", short: true });
    expect(heldLine(0, null)).toEqual({ text: "0 held, law sets no number", short: true });
  });

  it("says when the law gives no number", () => {
    expect(heldLine(2, null)).toEqual({ text: "2 held, law sets no number", short: false });
  });
});

describe("quotesLabel", () => {
  it("counts one quote and more", () => {
    expect(quotesLabel(1)).toBe("1 quote");
    expect(quotesLabel(2)).toBe("2 quotes");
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
