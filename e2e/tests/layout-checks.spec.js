/**
 * Layout gates for the multiplexer. Every page in MUX_PAGES is on the layout; the
 * 390px check applies to every page.
 */

import { test, expect } from "../fixtures/index.js";
import {
  ROSTER_COMPARISON_RUN_ID,
  SCALE_CHANGESET_ID,
  TEST_JURISDICTION_OCDID,
  TWO_BODY_JURISDICTION_OCDID,
} from "../fixtures/db.js";

const PAGES = [
  { name: "home", path: "/" },
  { name: "review-session", path: `/review/session?changeset_id=${SCALE_CHANGESET_ID}` },
  { name: "connect", path: "/connect" },
];

const MUX_PAGES = [
  { name: "review-session", path: `/review/session?changeset_id=${SCALE_CHANGESET_ID}` },
  // Checked as a default-role user, who holds no keys, so nothing shows under the heading.
  { name: "connect", path: "/connect", noPanes: true },
  { name: "review-landing", path: "/overview" },
  { name: "jurisdiction", path: `/${TEST_JURISDICTION_OCDID}` },
  // No pane of its own: its cards stand in for one, as the demo's bulk review.
  { name: "bulk-review", path: "/bulk-review", noPanes: true },
  { name: "pipelines", path: "/pipelines", admin: true },
  { name: "roster-comparison", path: `/roster-comparisons/${ROSTER_COMPARISON_RUN_ID}`, admin: true },
  { name: "roster-comparisons", path: "/roster-comparisons", admin: true },
  { name: "jurisdiction-activity", path: `/${TEST_JURISDICTION_OCDID}/activity` },
  // No pane: the county index is the page.
  { name: "localities", path: "/nj", noPanes: true },
  { name: "activity", path: "/activities" },
  { name: "changesets", path: "/activities/calendar", admin: true },
  { name: "imports", path: "/imports", admin: true },
  { name: "issues", path: "/issues", admin: true },
  // Its panes (coverage, recent activity) are in the sidebar, whose captions do not pin.
  { name: "home", path: "/", noPanes: true },
  { name: "gallery", path: "/gallery", admin: true },
];


// The frame is as wide as --page-width at most, centered in the window.
const frameIsCappedAndCentered = (page) =>
  page.evaluate(() => {
    const frame = document.querySelector('[data-layout="mux"]').getBoundingClientRect();
    const cap = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--page-width"));
    return frame.width <= cap && Math.abs(frame.left - (window.innerWidth - frame.right)) <= 1;
  });

// The sidebar's own captions sit still on its panel; every other pane title pins.
const BODY_PANE_TITLES = ".pane__title:not(.sectioned__rail .pane__title)";

const noHorizontalScroll = (page) =>
  page.evaluate(() => document.scrollingElement.scrollWidth <= window.innerWidth);

for (const entry of PAGES) {
  test(`${entry.name}: no horizontal scroll at 390 wide`, async ({ authenticatedPage: page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(entry.path);
    expect(await noHorizontalScroll(page)).toBe(true);
  });
}

test("jurisdiction with a roster: no horizontal scroll at 390 wide", async ({ maintainerPage: page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/${TWO_BODY_JURISDICTION_OCDID}`);
  await page.locator(".rail-actions").waitFor();
  expect(await noHorizontalScroll(page)).toBe(true);
});

for (const entry of MUX_PAGES) {
  test.describe(`multiplexer: ${entry.name}`, () => {
    test("frame capped and centered at 1440x900", async ({ authenticatedPage, adminPage }) => {
      const page = entry.admin ? adminPage : authenticatedPage;
      await page.setViewportSize({ width: 1440, height: 900 });
      await page.goto(entry.path);
      expect(await frameIsCappedAndCentered(page)).toBe(true);
    });

    test("narrow window: no horizontal scroll at 1024x768", async ({ authenticatedPage, adminPage }) => {
      const page = entry.admin ? adminPage : authenticatedPage;
      await page.setViewportSize({ width: 1024, height: 768 });
      await page.goto(entry.path);
      expect(await noHorizontalScroll(page)).toBe(true);
    });

    if (!entry.noPanes) test("narrow window: pane titles stay sticky at 1024x768", async ({ authenticatedPage, adminPage }) => {
      const page = entry.admin ? adminPage : authenticatedPage;
      await page.setViewportSize({ width: 1024, height: 768 });
      await page.goto(entry.path);
      const titles = page.locator(BODY_PANE_TITLES);
      await expect(titles.first()).toBeVisible();
      expect(await titles.first().evaluate((el) => getComputedStyle(el).position)).toBe("sticky");
    });

    if (!entry.noPanes) test("pane titles stay sticky at 1440x800", async ({ authenticatedPage, adminPage }) => {
      const page = entry.admin ? adminPage : authenticatedPage;
      await page.setViewportSize({ width: 1440, height: 800 });
      await page.goto(entry.path);
      const titles = page.locator(BODY_PANE_TITLES);
      await expect(titles.first()).toBeVisible();
      expect(await titles.first().evaluate((el) => getComputedStyle(el).position)).toBe("sticky");
    });
  });
}

// In a tall window a rail keeps its items together rather than spreading them down that height.
const RAIL_PAGES = [
  { name: "connect", path: "/connect" },
  { name: "issues", path: "/issues" },
  { name: "changesets", path: "/activities/calendar" },
  { name: "roles", path: "/roles" },
];

for (const entry of RAIL_PAGES) {
  test(`rail page ${entry.name}: rail items stay together in a tall window`, async ({ adminPage: page }) => {
    await page.setViewportSize({ width: 1440, height: 1600 });
    await page.goto(entry.path);
    const items = page.locator(".secnav__item, .rail-filters__item");
    const first = await items.nth(0).boundingBox();
    const second = await items.nth(1).boundingBox();
    expect(second.y - (first.y + first.height)).toBeLessThan(8);
  });
}
