/**
 * User story: browsing the full municipality list for a state — search, filter,
 * sort, and having that view state survive a reload via the URL.
 *
 * Client-side filter/sort/pagination/URL-param logic is unit-tested directly
 * (tests/municipalities-filter.test.ts, tests/municipalities-url-params.test.ts,
 * tests/municipalities-pagination.test.ts) — this spec verifies the real wiring:
 * the page loads with a live fetch, view state round-trips through the URL and
 * survives a reload (mirroring review-deep-link-stale.spec.js's URL-state
 * pattern), and controls actually mutate what's rendered in the table.
 *
 * Uses the shared NJ fixtures seeded by db.js (E2E Test City / City 2 / City 3 —
 * no `url`, no people, so all three classify as UNTRACKED) rather than
 * MAP_FIXTURES, whose jurisdiction row never gets a `scraped_at`, so its
 * "fresh"/"stale" names don't actually classify as fresh/stale.
 */

import { test, expect } from "../fixtures/index.js";

test.describe("Municipalities page", () => {
  test.beforeEach(async ({ page }) => {
    const responsePromise = page.waitForResponse(/\/api\/v1\/coverage\/nj\/municipalities/);
    await page.goto("/nj/municipalities");
    const res = await responsePromise;
    expect(res.status()).toBe(200);
  });

  test("renders the seeded municipality list", async ({ page }) => {
    await expect(page.locator(".municipalities-table__row", { hasText: "E2E Test City 2" })).toBeVisible();
    await expect(page.locator(".municipalities-table__row", { hasText: "E2E Test City 3" })).toBeVisible();
  });

  test("search filters the table, updates the URL, and survives a reload", async ({ page }) => {
    await page.locator(".municipalities-controls__search").fill("City 2");

    const rows = page.locator(".municipalities-table__row");
    await expect(rows).toHaveCount(1);
    await expect(rows.first()).toContainText("E2E Test City 2");
    await expect(page).toHaveURL(/[?&]q=City(\+|%20)2(&|$)/);

    await page.reload();
    await expect(page.locator(".municipalities-controls__search")).toHaveValue("City 2");
    await expect(page.locator(".municipalities-table__row")).toHaveCount(1);
  });

  test("status pill filters to an empty state, and Clear filters resets it", async ({ page }) => {
    await page.getByRole("group", { name: "Status" }).getByRole("button", { name: /Up to date/ }).click();

    await expect(page.locator(".municipalities-table__empty")).toBeVisible();
    await expect(page).toHaveURL(/[?&]status=fresh(&|$)/);

    await page.locator(".municipalities-table__empty button", { hasText: "Clear filters" }).click();

    await expect(page.locator(".municipalities-table__empty")).toHaveCount(0);
    await expect(page).toHaveURL(/\/nj\/municipalities$/);
  });

  test("sort toggles row order and updates the URL", async ({ page }) => {
    await page.locator(".municipalities-controls__search").fill("City");

    const nameCells = page.locator(".municipalities-table__row td:first-child");
    await expect(nameCells).toHaveCount(3);
    await expect(nameCells.first()).toContainText("E2E Test City");
    await expect(nameCells.last()).toContainText("E2E Test City 3");

    const nameHeader = page.locator(".municipalities-table th", { hasText: "Municipality" });
    await expect(nameHeader).toHaveAttribute("aria-sort", "ascending");
    await nameHeader.locator(".municipalities-table__sort-btn").click();

    await expect(nameCells.first()).toContainText("E2E Test City 3");
    await expect(page).toHaveURL(/[?&]dir=desc(&|$)/);
    // Screen readers hear the order; only the sorted column carries it.
    await expect(nameHeader).toHaveAttribute("aria-sort", "descending");
    await expect(page.locator(".municipalities-table th[aria-sort]")).toHaveCount(1);
  });

  test("per page is a segmented choice kept in the URL", async ({ page }) => {
    const perPage = page.getByRole("group", { name: "Per page" });
    await expect(perPage.getByRole("button", { name: "25" })).toHaveAttribute("aria-pressed", "true");

    await perPage.getByRole("button", { name: "50" }).click();

    await expect(page).toHaveURL(/[?&]per_page=50(&|$)/);
    await page.reload();
    await expect(page.getByRole("group", { name: "Per page" }).getByRole("button", { name: "50" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  test("the rail lists the states with their share scraped", async ({ page }) => {
    const newJersey = page.locator(".secnav").getByRole("link", { name: /New Jersey/ });
    await expect(newJersey).toHaveAttribute("href", "/nj/municipalities");
    await expect(newJersey.locator(".secnav__count")).toHaveText(/^\d+%$/);
    // The picked state shares the page link's URL, so only the page link is the current page.
    await expect(newJersey).toHaveAttribute("aria-current", "true");
    await expect(page.locator('.secnav [aria-current="page"]')).toHaveCount(1);
  });

  test("clicking a row's empty space opens its jurisdiction", async ({ page }) => {
    const row = page.locator(".municipalities-table__row", { hasText: "E2E Test City 2" });
    await row.locator(".municipalities-table__officials").click();

    await expect(page).not.toHaveURL(/\/municipalities/);
    await expect(page.locator(".jurisdiction-page__h1")).toHaveText("E2E Test City 2");
  });
});
