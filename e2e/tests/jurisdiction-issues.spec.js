/**
 * User story: a maintainer reads and dismisses one jurisdiction's issues from its own pages
 *
 * Given a reviewer reported a problem with E2E Test City's roster
 * When a maintainer opens its details page
 * Then the sidebar's issues section and the "issues" page link open its issues page
 * And the page lists the report under reviewers, after the three pipelines
 * And a dismissed report leaves the active list for the archived one, on the endpoint /issues/reported reads too
 * And a visitor or a contributor sees neither link, and the page sends them home
 *
 * Unstubbed: the counts, the outcomes and the lists come from the real endpoints over the seeded rows. Grouping
 * run issues by pipeline is tested in jurisdiction-issues.test.ts: E2E Test City 2, which has them, has a seeded
 * issue the API refuses.
 */

import { test, expect } from "../fixtures/index.js";
import { TEST_JURISDICTION_OCDID } from "../fixtures/db.js";

const DETAILS = `/${TEST_JURISDICTION_OCDID}`;
const ISSUES = `${DETAILS}/issues`;
const REPORTED_GROUP = "#issues-reported";
const REPORT_TITLE = "Jane Smith is no longer on the council";

const pageLinks = (page) => page.getByRole("navigation", { name: "jurisdiction" });

test("the sidebar's issues section opens the page, which lists the report under reviewers", async ({ maintainerPage: page }) => {
  await page.goto(DETAILS);
  await expect(pageLinks(page).getByRole("link", { name: "issues" })).toHaveAttribute("href", ISSUES);

  await page.getByRole("link", { name: /\d+ open: \d+ pipeline, \d+ reported/ }).click();

  await expect(page).toHaveURL(ISSUES);
  await expect(page.locator(REPORTED_GROUP)).toContainText(REPORT_TITLE);
  await expect(page.locator("tbody")).toHaveCount(4);
});

test("a dismissed report moves to archived, for the admin issues page too", async ({ maintainerPage: page }) => {
  await page.goto(ISSUES);
  const row = page.locator(REPORTED_GROUP).locator("tr", { hasText: REPORT_TITLE });
  await row.getByRole("button", { name: "Dismiss" }).click();
  await page.getByRole("button", { name: "Confirm" }).click();

  await expect(page.locator(REPORTED_GROUP)).not.toContainText(REPORT_TITLE);

  await page.locator(".rail-filters__item", { hasText: "archived" }).click();
  await expect(page.locator(REPORTED_GROUP)).toContainText(REPORT_TITLE);

  const archived = await page.request.get(
    `/api/v1/pipeline_runs/issues?kind=changeset&show_archived=true&jurisdiction_ocdid=${encodeURIComponent(TEST_JURISDICTION_OCDID)}`,
  );
  const titles = (await archived.json()).data.map((issue) => issue.issue.data.title);
  expect(titles).toContain(REPORT_TITLE);
});

test("a contributor sees no issues link, and the page sends them home", async ({ authenticatedPage: page }) => {
  await page.goto(DETAILS);
  await expect(pageLinks(page).getByRole("link", { name: "activity" })).toBeVisible();
  await expect(pageLinks(page).getByRole("link", { name: "issues" })).toHaveCount(0);
  await expect(page.getByText(/open: \d+ pipeline/)).toHaveCount(0);

  await page.goto(ISSUES);
  await expect(page).toHaveURL("/");
});

test("a visitor sees no issues link, and the page sends them home", async ({ page }) => {
  await page.goto(DETAILS);
  await expect(page.getByRole("link", { name: "issues" })).toHaveCount(0);

  await page.goto(ISSUES);
  await expect(page).toHaveURL("/");
});
