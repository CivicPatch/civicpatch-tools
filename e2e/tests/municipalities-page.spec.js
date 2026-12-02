/**
 * User story: browsing a state's localities by county, at `/{state}`.
 *
 * Grouping and search are unit-tested (tests/county-index-model.test.ts); this spec checks the real
 * wiring: the page reads the live list, each locality sits under the counties db.js seeds for it
 * (COUNTY_FIXTURES: one place in both, the rest of NJ under "no county"), and its links reach the
 * records by ocdid.
 */

import { test, expect } from "../fixtures/index.js";
import { COUNTY_FIXTURES } from "../fixtures/db.js";

const group = (page, heading) =>
  page.locator(".county-index__group", { has: page.locator(".county-index__county", { hasText: heading }) });

test.describe("Localities page", () => {
  test.beforeEach(async ({ page }) => {
    const responsePromise = page.waitForResponse(/\/api\/v1\/coverage\/nj\/local/);
    await page.goto("/nj");
    expect((await responsePromise).status()).toBe(200);
  });

  test("lists each locality under every county it sits in, the rest under no county", async ({ page }) => {
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("new jersey");
    await expect(group(page, "E2E East County")).toContainText("E2E Test City");
    await expect(group(page, "E2E East County")).toContainText("E2E Map Fresh");
    await expect(group(page, "E2E West County")).toContainText("E2E Map Fresh");
    await expect(group(page, "E2E West County")).toContainText("E2E Map Stale");
    await expect(group(page, "no county")).toContainText("E2E Test City 2");
  });

  test("a county heading links to the county's record", async ({ page }) => {
    const county = page.locator(".county-index__county").getByRole("link", { name: "E2E East County" });
    await expect(county).toHaveAttribute("href", `/${encodeURI(COUNTY_FIXTURES.east)}`);
  });

  test("search keeps matching localities, or a whole county when its name matches", async ({ page }) => {
    const search = page.getByRole("searchbox", { name: "search localities or counties" });

    await search.fill("City 2");
    await expect(page.locator(".county-index__locality")).toHaveText(["E2E Test City 2"]);

    await search.fill("west county");
    await expect(page.locator(".county-index__group")).toHaveCount(1);
    await expect(page.locator(".county-index__locality")).toHaveText(["E2E Map Fresh", "E2E Map Stale"]);
  });

  test("signed out, the other states sit beside the index with no multiplexer", async ({ page }) => {
    const states = page.getByRole("complementary", { name: "other states" });
    await expect(states.getByRole("link", { name: "Texas" })).toHaveAttribute("href", "/tx");
    await expect(states.locator('[aria-current="page"]')).toHaveText("New Jersey");
    await expect(page.locator('[data-layout="mux"]')).toHaveCount(0);
  });

  test("a locality opens its record", async ({ page }) => {
    await group(page, "no county").getByRole("link", { name: "E2E Test City 2" }).click();

    await expect(page).toHaveURL(/\/ocd-jurisdiction\//);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("e2e test city 2");
  });
});

test("signed in, the same index sits in the multiplexer beside the states rail", async ({ authenticatedPage: page }) => {
  await page.goto("/nj");
  const newJersey = page.locator(".secnav").getByRole("link", { name: /New Jersey/ });
  await expect(newJersey).toHaveAttribute("href", "/nj");
  await expect(newJersey.locator(".secnav__count")).toHaveText(/^\d+%$/);
  await expect(newJersey).toHaveAttribute("aria-current", "true");
  await expect(page.locator('[data-layout="mux"] .county-index')).toBeVisible();
});
