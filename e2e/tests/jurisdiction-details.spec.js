/**
 * User story: a maintainer reads a jurisdiction's record and its activity
 *
 * Given I am a maintainer on the test jurisdiction
 * Then an empty detail reads "none" rather than vanishing
 * And the website has its own "edit" link, which opens the website for editing
 * When I open the jurisdiction's activity
 * Then its title names the jurisdiction and the newest entry starts open
 *
 * Seeded, not stubbed: the jurisdiction and its changesets come from the e2e database.
 */

import { test, expect } from "../fixtures/index.js";
import { TEST_JURISDICTION_OCDID } from "../fixtures/db.js";

test("details read none when empty, and the website has its own edit link", async ({
  maintainerPage: page,
}) => {
  await page.goto(`/${TEST_JURISDICTION_OCDID}`);
  // The details are read-only until the page is in edit mode.
  await page.locator(".rail-actions").getByRole("button", { name: "edit", exact: true }).click();
  const details = page.locator(".jurisdiction-details__fields");
  await expect(details.locator(".jurisdiction-details__none").first()).toHaveText("none");

  await details.getByRole("button", { name: "edit" }).click();
  await expect(details.getByRole("button", { name: "edit" })).toHaveCount(0);
  await expect(details.locator("input").first()).toBeVisible();
});

test("activity names the jurisdiction and opens the newest entry", async ({
  maintainerPage: page,
}) => {
  await page.goto(`/${TEST_JURISDICTION_OCDID}/activity`);
  await expect(page.locator(".page-head__title")).toHaveText(/ activity$/);
  await expect(page.locator("details.tl-entry").first()).toHaveAttribute("open", "");
});
