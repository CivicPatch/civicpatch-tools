/**
 * User story: a maintainer keeps a place's laws on its page, one per kind
 *
 * Given I am a maintainer on the test jurisdiction
 * When I save a charter link, save the charter again with a new link, and remove it
 * Then the list shows one charter row at each step, the second save replacing the first link in place,
 * and the activity feed has a jurisdiction-edit line for each of the three writes
 * Given I am signed in without maintainer rights
 * Then I see the seeded law's kind and name as text, with no Remove and no save form
 *
 * Seeded, not stubbed: the writes go to the real law routes and the e2e database.
 */

import { test, expect } from "../fixtures/index.js";
import { TEST_JURISDICTION_OCDID, TEST_LAW_URL } from "../fixtures/db.js";

const CHARTER_URL = "https://e2e-laws.example.gov/charter";
const NEW_CHARTER_URL = "https://e2e-laws.example.gov/charter-2024";

test("a maintainer saves, replaces and removes a law, and the feed logs each", async ({ maintainerPage: page }) => {
  const startedAt = new Date().toISOString();
  await page.goto(`/${TEST_JURISDICTION_OCDID}`);
  const laws = page.locator("#laws");
  const charters = laws.locator(".governing-law__row", { hasText: "Charter" }).filter({ has: page.locator("a") });

  const form = laws.locator("form");
  const link = form.getByLabel("Link to the law's table of contents");
  await form.getByLabel("Kind of the law to save").selectOption("charter");
  await link.fill(CHARTER_URL);
  await form.getByRole("button", { name: "Save" }).click();
  await expect(laws.locator(`a[href="${CHARTER_URL}"]`)).toHaveCount(1);
  await expect(link).toHaveValue("");

  await form.getByLabel("Kind of the law to save").selectOption("charter");
  await link.fill(NEW_CHARTER_URL);
  await form.getByRole("button", { name: "Save" }).click();
  await expect(laws.locator(`a[href="${NEW_CHARTER_URL}"]`)).toHaveCount(1);
  await expect(laws.locator(`a[href="${CHARTER_URL}"]`)).toHaveCount(0);
  await expect(charters).toHaveCount(1);

  await charters.getByRole("button", { name: "Remove Charter" }).click();
  await expect(laws.locator(`a[href="${NEW_CHARTER_URL}"]`)).toHaveCount(0);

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
  await expect(row).toContainText("E2E Municipal Code");
  await expect(laws.getByRole("button", { name: /^Remove/ })).toHaveCount(0);
  await expect(laws.locator("form")).toHaveCount(0);
});
