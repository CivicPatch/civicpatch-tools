/**
 * User story: an admin sees how each pipeline went, and what runs now, on the pipeline issues page
 *
 * Given E2E Test City 2's people run failed (a pipeline error) and its law run warned (source blocked)
 * And E2E Test City has a people run in flight at 40%
 * When I open /issues
 * Then picking a pipeline's outcome count in the flow picks that pipeline and outcome in the rail,
 *   and the issue list asks for that outcome
 * And the jurisdictions list shows each jurisdiction's three pipelines, and a cell opens its panel
 * And only running now turns the flow to runs by step, with their progress
 * And a running pipeline can be cancelled from the panel
 *
 * Unstubbed: the flow, the rows and the issue list come from the real endpoints over the seeded
 * runs and their seeded pipeline_outcomes rows, so a change to their shapes fails here. How a run
 * becomes an outcome is tested in test_pipeline_outcome_refresh.py, not here. Cancel is stubbed: it reaches Temporal. Counts are
 * not asserted: other fixtures add runs and issues to the same states.
 */

import { test, expect } from "../fixtures/index.js";

const PAGE = "/issues";

const rowOf = (page, slug) =>
  page.locator(".outcome-table tbody tr").filter({ has: page.locator(`a[href*="${slug}/"]`) });

const card = (page, name) => page.getByRole("region", { name: new RegExp(`Pipeline \\d, ${name}`) });

test("an outcome count in the flow picks its pipeline and narrows the lists", async ({ adminPage: page }) => {
  await page.goto(PAGE);

  const listed = page.waitForRequest((request) => /\/pipeline_runs\/issues\?.*outcome=failed/.test(request.url()));
  await card(page, "People").getByRole("button", { name: /^failed:/ }).click();
  await listed;

  await expect(page).toHaveURL(/pipeline=people_collector/);
  await expect(page.getByRole("radio", { name: "3 people" })).toBeChecked();
  await page.locator(".outcome-views__item", { hasText: "Jurisdictions" }).click();
  await expect(rowOf(page, "e2e_test_2").locator("td").nth(2)).toContainText("Pipeline error");
});

test("the jurisdictions list shows a jurisdiction's pipelines and its panel lists the issues", async ({ adminPage: page }) => {
  await page.goto(`${PAGE}?list=jurisdictions`);
  await page.getByRole("searchbox").fill("E2E Test City 2");
  await page.getByRole("searchbox").press("Enter");

  const row = rowOf(page, "e2e_test_2");
  await expect(row.locator("td").nth(0)).toContainText("Source blocked");
  await row.locator("td").nth(0).getByRole("button").click();

  const panel = page.getByRole("complementary", { name: "Jurisdiction" });
  await expect(panel).toContainText("E2E Test City 2");
  await expect(panel).toContainText("latest run, 1 issue");
  await expect(panel).toContainText("source_blocked");
});

test("only running now shows runs by step, with their progress", async ({ adminPage: page }) => {
  await page.goto(PAGE);
  await page.getByText("only running now").click();

  await card(page, "People").getByRole("button", { name: /crawl_page/ }).click();

  const row = rowOf(page, "e2e_test");
  await expect(row.locator("td").nth(2)).toContainText("40%");
});

test("a running pipeline is cancelled from the panel", async ({ adminPage: page }) => {
  const cancelled = { url: null };
  await page.route("**/api/v1/pipeline_runs/*/cancel", async (route) => {
    cancelled.url = route.request().url();
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ data: {} }) });
  });
  await page.goto(`${PAGE}?list=jurisdictions&running=true`);

  await rowOf(page, "e2e_test").locator("td").nth(2).getByRole("button").click();
  await page.getByRole("complementary", { name: "Jurisdiction" }).getByRole("button", { name: "cancel" }).click();

  await expect.poll(() => cancelled.url).toContain("00000000-0000-0000-dddd-000000000001");
});
