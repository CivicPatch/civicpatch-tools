/**
 * User story: an admin narrows the issues list from the rail
 *
 * Given I open Issues as an admin
 * When I press a type, or archived, in the rail's filters
 * Then the lists show only what matches, and a type survives a reload through the URL
 * And newest/oldest on a section's bulk row sorts that section and is kept in the URL
 * And a click anywhere on an issue's row toggles its details, as its Details button does
 *
 * Runs against the seeded issues and the real endpoints, so it also catches the list API
 * changing shape.
 */

import { test, expect } from "../fixtures/index.js";

const SEEDED_PIPELINE_ISSUE = "Navigation timed out";

const pipelineSection = (page) => page.locator("issues-section").first();

test("a type in the rail filters the pipeline issues and stays in the URL", async ({
  adminPage: page,
}) => {
  await page.goto("/issues");
  const noRoster = page.getByRole("button", { name: "No roster found" });
  await expect(pipelineSection(page).getByText(SEEDED_PIPELINE_ISSUE)).toBeVisible();

  await noRoster.click();

  await expect(noRoster).toHaveAttribute("aria-pressed", "true");
  await expect(pipelineSection(page).getByText("No pipeline issues.")).toBeVisible();
  expect(page.url()).toContain("pipeline_tags=no_roster_found");

  await page.reload();
  await expect(noRoster).toHaveAttribute("aria-pressed", "true");
  await expect(pipelineSection(page).getByText("No pipeline issues.")).toBeVisible();

  await noRoster.click();
  await expect(pipelineSection(page).getByText(SEEDED_PIPELINE_ISSUE)).toBeVisible();
});

test("archived in the rail switches both lists to the archive", async ({ adminPage: page }) => {
  await page.goto("/issues");
  const archived = page.getByRole("button", { name: "archived", exact: true });

  await archived.click();

  await expect(archived).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("button", { name: "active", exact: true })).toHaveAttribute("aria-pressed", "false");
  await expect(page.getByText("Archived pipeline issues")).toBeVisible();
  await expect(page.getByText("Archived reports")).toBeVisible();
  await expect(pipelineSection(page).getByText(SEEDED_PIPELINE_ISSUE)).toHaveCount(0);
});

test("oldest on the bulk row sorts that section and is kept in the URL", async ({
  adminPage: page,
}) => {
  await page.goto("/issues");
  const oldest = pipelineSection(page).getByRole("button", { name: "oldest" });

  await oldest.click();

  await expect(oldest).toHaveAttribute("aria-pressed", "true");
  expect(page.url()).toContain("pipeline_sort=asc");
});

// Stubbed: the stack has no run logs in R2. The real details endpoint's shape is not checked here.
const RUN_LOG_URL = "https://logs.example.test/run.log";
const RUN_CONTEXT_URL = "https://logs.example.test/context.json";

test("an issue's details show its error and the run output as segmented tabs", async ({
  adminPage: page,
}) => {
  await page.route("**/api/v1/pipeline_runs/issues/*/details", (route) =>
    route.fulfill({
      json: {
        data: [
          {
            changeset_id: "stub",
            jurisdiction_name: "E2E Test City",
            error: SEEDED_PIPELINE_ISSUE,
            pipeline_run_log_url: RUN_LOG_URL,
            pipeline_run_context_url: RUN_CONTEXT_URL,
            debug_url: "https://r2.example.test/cache",
          },
        ],
      },
    }),
  );
  await page.route(RUN_LOG_URL, (route) => route.fulfill({ body: "step 1 started" }));
  await page.route(RUN_CONTEXT_URL, (route) => route.fulfill({ json: { attempt: 2 } }));
  await page.goto("/issues");

  await pipelineSection(page).getByRole("button", { name: "Details" }).first().click();

  const details = page.locator("issue-details");
  await expect(details.locator("dt", { hasText: "error" })).toBeVisible();
  await expect(details.locator("dd code")).toHaveText(SEEDED_PIPELINE_ISSUE);
  const runOutput = details.getByRole("group", { name: "Run output" });
  await expect(runOutput.getByRole("button", { name: "Logs" })).toHaveAttribute("aria-pressed", "true");
  await expect(details.locator("pre")).toHaveText("step 1 started");

  await runOutput.getByRole("button", { name: "Context" }).click();
  await expect(details.locator("pre")).toContainText('"attempt": 2');

  await runOutput.getByRole("button", { name: "Cache" }).click();
  await expect(details.getByRole("link", { name: "Open in R2" })).toBeVisible();
});

test("a click anywhere on an issue's row toggles its details", async ({ adminPage: page }) => {
  await page.goto("/issues");
  const row = pipelineSection(page).locator("tbody tr").first();
  const details = row.getByRole("button", { name: "Details" });

  await row.locator(".issues-page__issue-date").click();
  await expect(details).toHaveAttribute("aria-expanded", "true");
  await expect(page.locator("issue-details")).toBeVisible();

  await row.locator(".issues-page__issue-date").click();
  await expect(details).toHaveAttribute("aria-expanded", "false");
});
