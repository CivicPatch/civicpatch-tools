/**
 * User story: a visitor with no account reads a place, what changed there, and its state.
 *
 * With no cookie, the place page, its activity and the state page each load in the home page's
 * frame, without the multiplexer or any maintainer control; the activity drops scrape page counts
 * (costs reach admins only, from the API itself). The signed-in twin of the activity check proves
 * the seeded entry has a page count to hide, so the signed-out half cannot pass for want of data.
 */

import { test, expect } from "../fixtures/index.js";
import { COUNTY_FIXTURES, TEST_JURISDICTION_OCDID } from "../fixtures/db.js";

const PLACE = `/${TEST_JURISDICTION_OCDID}`;
const ACTIVITY = `${PLACE}/activity`;
const MAINTAINER_CONTROLS = ["Manage organizations", "Report an issue", /scrape/i];

test.describe("Visitor pages", () => {
  test("the place page loads read-only, in the home's frame", async ({ page }) => {
    const response = await page.goto(PLACE);
    expect(response.status()).toBe(200);

    await expect(page.getByRole("heading", { level: 1 })).toHaveText("e2e test city");
    await expect(page.locator('[data-layout="mux"]')).toHaveCount(0);
    await expect(page.locator("civ-roster-editor")).toHaveCount(0);
    for (const name of MAINTAINER_CONTROLS) {
      await expect(page.getByRole("button", { name })).toHaveCount(0);
    }
    await expect(page.getByRole("link", { name: "what changed" })).toHaveAttribute("href", ACTIVITY);
  });

  test("report a problem sends a visitor to sign in and back", async ({ page }) => {
    await page.goto(PLACE);
    const report = page.getByRole("link", { name: "report a problem" });
    const href = new URL(await report.getAttribute("href"), "https://civicpatch.test");
    expect(href.pathname).toBe("/login");
    expect(href.searchParams.get("next")).toBe(PLACE);
  });

  test("the activity page hides page counts from visitors", async ({ page }) => {
    const response = await page.goto(ACTIVITY);
    expect(response.status()).toBe(200);
    await expect(page.locator(".tl-entry").first()).toBeVisible();
    await expect(page.locator(".tl-entry__summary", { hasText: /\d+ pages?\b/ })).toHaveCount(0);
  });

  test("a county's page lists the localities in it", async ({ page }) => {
    const response = await page.goto(`/${COUNTY_FIXTURES.east}`);
    expect(response.status()).toBe(200);
    const section = page.getByRole("region", { name: "localities in this county" });
    await expect(section.getByRole("link")).toHaveText(["E2E Map Fresh", "E2E Test City"]);
  });

  test("the state page loads with its counties and no multiplexer", async ({ page }) => {
    const response = await page.goto("/nj");
    expect(response.status()).toBe(200);
    await expect(page.locator(".county-index__group").first()).toBeVisible();
    await expect(page.locator('[data-layout="mux"]')).toHaveCount(0);
  });
});

test("signed in, the same activity entry shows its page count", async ({ authenticatedPage: page }) => {
  await page.goto(ACTIVITY);
  await expect(page.locator(".tl-entry__summary", { hasText: /\b1 page(?!s)/ })).toBeVisible();
});
