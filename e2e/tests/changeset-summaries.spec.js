/**
 * User story: a maintainer looks for where to intervene
 *
 * Given pipelines have been running across states
 * When I open the calendar, I see this month's days with the runs each pipeline started on each
 * And a day opens under its week into the runs it counts, kept in the URL
 *
 * The read path is NOT stubbed: the rollup, month and day endpoints answer from the seeded
 * database, so this catches the backend changing their shape.
 */

import { test, expect } from "../fixtures/index.js";

const PAGE = "/calendar";

// A day something ran on: a day with only an election or a scheduled run opens empty.
const openableDay = (page) => page.locator("button.cs-day:has(.cs-day__count)").first();

test("a day with runs opens into the list it counts", async ({ authenticatedPage: page }) => {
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
