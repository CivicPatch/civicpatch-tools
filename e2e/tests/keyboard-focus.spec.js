/**
 * User story: a keyboard user can see where they are
 *
 * Given I move through a page with Tab only
 * Then every control I reach shows the focus ring, or, for a link that stands for its whole row,
 *   the row it covers does
 *
 * Seeded pages, real stylesheets: this checks the computed outline of what is focused, which is
 * what a sighted keyboard user sees. It stops after a fixed number of Tabs per page.
 */

import { test, expect } from "../fixtures/index.js";
import { SCALE_CHANGESET_ID, TEST_JURISDICTION_OCDID } from "../fixtures/db.js";

const TABS = 40;

const PAGES = [
  { name: "home", path: "/" },
  { name: "review session", path: `/review/session?changeset_id=${SCALE_CHANGESET_ID}` },
  { name: "jurisdiction", path: `/${TEST_JURISDICTION_OCDID}` },
];

// The focused element's ring, or its row's when the row carries it (the documented exceptions).
const ringOfFocused = (page) =>
  page.evaluate(() => {
    const el = document.activeElement;
    if (!el || el === document.body) return { ok: true, what: "body" };
    const hasRing = (node) => {
      const cs = getComputedStyle(node);
      return cs.outlineStyle !== "none" && parseFloat(cs.outlineWidth) > 0;
    };
    const row = el.closest(".activity-row, .blog-list__item, .blog-updates__row");
    const ok = hasRing(el) || (row !== null && hasRing(row));
    const what = `${el.tagName.toLowerCase()}.${String(el.className).split(" ")[0]} "${(el.textContent || el.getAttribute("aria-label") || "").trim().slice(0, 30)}"`;
    return { ok, what };
  });

for (const entry of PAGES) {
  test(`${entry.name}: every control reached by Tab shows a ring`, async ({ maintainerPage: page }) => {
    await page.goto(entry.path);
    await page.waitForLoadState("networkidle");
    const missing = [];
    for (let i = 0; i < TABS; i++) {
      await page.keyboard.press("Tab");
      const { ok, what } = await ringOfFocused(page);
      if (!ok) missing.push(what);
    }
    expect(missing).toEqual([]);
  });
}
