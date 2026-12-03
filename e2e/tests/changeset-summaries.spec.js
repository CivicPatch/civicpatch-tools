/**
 * User story: a maintainer looks for where to intervene
 *
 * Given scrapes and imports have been running across states
 * When I open the changesets calendar, I see this month's days with what ran on each
 * And a day opens under its week into the changesets it counts, kept in the URL
 * And a state in the rail narrows the month to that state
 * And "waiting by state" lists what waits on a reviewer, oldest first
 *
 * The read path is NOT stubbed: the rollup, month and day endpoints answer from the seeded
 * database, so this catches the backend changing their shape.
 */

import { test, expect } from "../fixtures/index.js";

const PAGE = "/activities/calendar";

const openableDay = (page) => page.locator("button.cs-day").first();

test("a day with changesets opens into the list it counts", async ({ authenticatedPage: page }) => {
  await page.goto(PAGE);
  const day = openableDay(page);
  await expect(day).toBeVisible();

  await day.click();
  await expect(day).toHaveAttribute("aria-expanded", "true");
  const detail = page.locator("civ-calendar-day");
  await expect(detail.locator("tbody tr").first()).toBeVisible();
  await expect(page).toHaveURL(/[?&]day=\d{4}-\d{2}-\d{2}/);

  await detail.getByRole("button", { name: "close" }).click();
  await expect(detail).toHaveCount(0);
  await expect(page).not.toHaveURL(/day=/);
});

test("an open day survives a reload", async ({ authenticatedPage: page }) => {
  await page.goto(PAGE);
  await openableDay(page).click();
  await expect(page.locator("civ-calendar-day tbody tr").first()).toBeVisible();

  await page.reload();
  await expect(page.locator("civ-calendar-day tbody tr").first()).toBeVisible();
});

// The month's total, from the grid pane's title ("all states, 11 changesets").
const monthTotal = async (page) =>
  Number((await page.locator(".pane__title-right").first().textContent()).match(/(\d+) changesets/)[1]);

test("a state in the rail narrows the month to it", async ({ authenticatedPage: page }) => {
  await page.goto(PAGE);
  await expect(openableDay(page)).toBeVisible();
  const everyState = await monthTotal(page);
  await page.locator(".secnav").getByRole("link", { name: "New Jersey" }).click();

  await expect(page).toHaveURL(/state=nj/);
  await expect(page.locator(".pane__title-right").first()).toContainText("New Jersey");
  await expect(page.locator(".secnav").getByRole("link", { name: "New Jersey" })).toHaveAttribute(
    "aria-current",
    "true",
  );
  // Other states ran this month too, so New Jersey alone is fewer.
  expect(await monthTotal(page)).toBeLessThan(everyState);
});

test("waiting by state puts the oldest wait first", async ({ authenticatedPage: page }) => {
  await page.goto(PAGE);
  const rows = page.locator(".cs-waiting tbody tr");
  await expect(rows.first()).toBeVisible();

  const oldest = await rows.locator("td:nth-child(3)").allTextContents();
  const days = oldest.map((text) => Number.parseInt(text, 10) || 0);
  expect(days).toEqual([...days].sort((a, b) => b - a));
});
