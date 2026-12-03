/**
 * User story: an admin sees what runs where on the pipelines page
 *
 * Given a jurisdiction has a people run in flight (the seeded NJ run, at 40%)
 * When I open /pipelines
 * Then its row shows its three pipelines side by side, people running at 40%
 * And the flow lists the three pipelines in run order, none picked
 * And picking one filters the running rows to it, says so in the main pane, and "show all" undoes it
 *
 * Unstubbed: the rows come from the real `/by_jurisdiction` over the seeded run, so a change to
 * that endpoint's shape fails here. The rail's counts are not asserted: they sum every state's
 * due candidates, which the shared fixtures do not hold still.
 */

import { test, expect } from "../fixtures/index.js";

const PAGE = "/pipelines";

const seededRow = (page) =>
  page.locator(".jurisdiction-runs__row").filter({
    has: page.locator('a[href*="e2e_test"]'),
  });

test("a jurisdiction with a run in flight shows its three pipelines", async ({ adminPage: page }) => {
  await page.goto(PAGE);
  const row = seededRow(page);

  await expect(row.locator(".jurisdiction-runs__cell")).toHaveCount(3);
  const people = row.locator(".jurisdiction-runs__cell").nth(2);
  await expect(people).toHaveClass(/jurisdiction-runs__cell--running/);
  await expect(people).toContainText("40%");
});

test("the flow lists the pipelines in run order, none picked", async ({ adminPage: page }) => {
  await page.goto(PAGE);
  const steps = page.locator(".pipeline-flow__step");

  await expect(steps).toHaveCount(3);
  await expect(steps.nth(0)).toContainText("Governing law");
  await expect(steps.nth(2)).toContainText("People");
  await expect(page.getByRole("radiogroup", { name: "Pipeline" }).getByRole("radio", { checked: true })).toHaveCount(0);
});

test("picking a pipeline in the flow filters the running rows and says so", async ({ adminPage: page }) => {
  await page.goto(PAGE);
  await expect(seededRow(page)).toBeVisible();

  await page.locator(".pipeline-flow__step", { hasText: "Governing law" }).click();
  await expect(page).toHaveURL(/pipeline=governing_law_collector/);
  await expect(page.getByRole("radio", { name: "Governing law" })).toBeChecked();
  await expect(page.locator(".pipelines-page__filter")).toContainText("showing governing law");
  await expect(seededRow(page)).toHaveCount(0);

  await page.getByRole("button", { name: "show all pipelines" }).click();
  await expect(page.locator(".pipelines-page__filter")).toHaveCount(0);
  await expect(seededRow(page)).toBeVisible();
});
