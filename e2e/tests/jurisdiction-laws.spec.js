/**
 * User story: a maintainer keeps a place's laws on its page
 *
 * Given I am a maintainer on the test jurisdiction
 * When I add a charter link, add it again, change its kind to a code library, and remove it
 * Then the list shows each change, the second add is refused with my link kept,
 * and the activity feed has a jurisdiction-edit line for each of the three writes
 * Given I am signed in without maintainer rights
 * Then I see the seeded law's kind as text, with no kind select, no Remove and no add form
 *
 * Seeded, not stubbed: the writes go to the real law routes and the e2e database.
 */

import { test, expect } from "../fixtures/index.js";
import { TEST_JURISDICTION_OCDID, TEST_LAW_URL } from "../fixtures/db.js";

const CHARTER_URL = "https://e2e-laws.example.gov/charter";

test("a maintainer adds, re-kinds and removes a law, and the feed logs each", async ({ maintainerPage: page }) => {
  const startedAt = new Date().toISOString();
  await page.goto(`/${TEST_JURISDICTION_OCDID}`);
  const laws = page.locator("#laws");

  const form = laws.locator("form");
  const link = form.getByLabel("Link of the new law");
  await form.getByLabel("Kind of the new law").selectOption("charter");
  await link.fill(CHARTER_URL);
  await form.getByRole("button", { name: "Add" }).click();
  const row = laws.locator(".governing-law__row", { has: page.locator(`a[href="${CHARTER_URL}"]`) });
  await expect(row).toContainText("added by hand");
  await expect(link).toHaveValue("");

  await link.fill(CHARTER_URL);
  await form.getByRole("button", { name: "Add" }).click();
  await expect(laws.getByRole("alert")).toBeVisible();
  await expect(link).toHaveValue(CHARTER_URL);
  await link.fill("");

  const changed = page.waitForResponse((response) => response.request().method() === "PUT" && response.ok());
  await row.getByRole("combobox").selectOption("code");
  await changed;
  await expect(row.getByRole("combobox")).toHaveValue("code");

  await row.getByRole("button", { name: "Remove" }).click();
  await expect(laws.locator(`a[href="${CHARTER_URL}"]`)).toHaveCount(0);

  // A lone row's feed line carries no field values, so this counts lines rather than reading them.
  const lines = await linesSince(page, startedAt);
  expect(lines.map((line) => line.kind)).toEqual(["edits", "edits", "edits"]);
});

async function linesSince(page, since) {
  const response = await page.request.get("/api/v1/activities?per_page=100");
  const body = await response.json();
  return body.data.filter((line) => line.jurisdiction_ocdid === TEST_JURISDICTION_OCDID && line.started_at >= since);
}

test("a signed-in user without maintainer rights reads the list without controls", async ({
  authenticatedPage: page,
}) => {
  await page.goto(`/${TEST_JURISDICTION_OCDID}`);
  const laws = page.locator("#laws");

  const row = laws.locator(".governing-law__row", { has: page.locator(`a[href="${TEST_LAW_URL}"]`) });
  await expect(row).toContainText("Code library");
  await expect(row).toContainText("listed by E2E code list");
  await expect(row.getByRole("combobox")).toHaveCount(0);
  await expect(laws.getByRole("button", { name: /^Remove/ })).toHaveCount(0);
  await expect(laws.locator("form")).toHaveCount(0);
});
