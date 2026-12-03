/**
 * User story: an admin narrows the issues list from the rail
 *
 * Given I open Issues as an admin
 * When I press a type, or archived, in the rail's filters
 * Then the lists show only what matches, and a type survives a reload through the URL
 * And a pipeline, or a state, picked in the rail narrows the pipeline issues and is kept in the URL
 * And newest/oldest on a section's bulk row sorts that section and is kept in the URL
 * And a click anywhere on an issue's row toggles its details, as its Details button does
 * And a blocked charter's details name what is missing and each url tried, with why it was not read
 *
 * Runs against the seeded issues and the real endpoints, so it also catches the list API
 * changing shape.
 */

import { test, expect } from "../fixtures/index.js";
import { BLOCKED_CHARTER_URL } from "../fixtures/db.js";

const SEEDED_PIPELINE_ISSUE = "Navigation timed out";

const pipelineSection = (page) => page.locator("issues-section").first();

test("a type in the rail filters the pipeline issues and stays in the URL", async ({
  adminPage: page,
}) => {
  await page.goto("/issues");
  const noRoster = page.getByRole("checkbox", { name: "No roster found" });
  await expect(pipelineSection(page).getByText(SEEDED_PIPELINE_ISSUE)).toBeVisible();

  await page.locator(".rail-filters__item", { hasText: "No roster found" }).click();

  await expect(noRoster).toBeChecked();
  await expect(pipelineSection(page).getByText("No pipeline issues.")).toBeVisible();
  expect(page.url()).toContain("pipeline_tags=no_roster_found");

  await page.reload();
  await expect(noRoster).toBeChecked();
  await expect(pipelineSection(page).getByText("No pipeline issues.")).toBeVisible();

  await page.locator(".rail-filters__item", { hasText: "No roster found" }).click();
  await expect(pipelineSection(page).getByText(SEEDED_PIPELINE_ISSUE)).toBeVisible();
});

test("archived in the rail switches the pipeline issues to the archive", async ({ adminPage: page }) => {
  await page.goto("/issues");
  const archived = page.getByRole("radio", { name: "archived" });

  await page.locator(".rail-filters__item", { hasText: "archived" }).click();

  await expect(archived).toBeChecked();
  await expect(page.getByRole("radio", { name: "active", exact: true })).not.toBeChecked();
  await expect(page.getByText("Archived pipeline issues")).toBeVisible();
  await expect(pipelineSection(page).getByText(SEEDED_PIPELINE_ISSUE)).toHaveCount(0);
});

test("archived in the rail switches the reported issues to the archive", async ({ adminPage: page }) => {
  await page.goto("/issues/reported");

  await page.locator(".rail-filters__item", { hasText: "archived" }).click();

  await expect(page.getByText("Archived reports")).toBeVisible();
  await expect(page.locator(".rail-filters__group", { hasText: "pipeline" })).toHaveCount(0);
});

test("a pipeline in the rail narrows the pipeline issues to that pipeline's runs", async ({ adminPage: page }) => {
  await page.goto("/issues");
  await expect(pipelineSection(page).getByText(SEEDED_PIPELINE_ISSUE)).toBeVisible();

  // The seeded issue hangs off a people run, so the law pipeline has none of it.
  await page.locator(".rail-filters__item", { hasText: "1 governing law" }).click();
  expect(page.url()).toContain("pipeline=governing_law_collector");
  await expect(pipelineSection(page).getByText(SEEDED_PIPELINE_ISSUE)).toHaveCount(0);

  await page.locator(".rail-filters__item", { hasText: "3 people" }).click();
  await expect(pipelineSection(page).getByText(SEEDED_PIPELINE_ISSUE)).toBeVisible();
});

test("a state in the rail's flat list narrows the issues to that state", async ({ adminPage: page }) => {
  await page.goto("/issues");

  await page.locator(".rail-filters__item", { hasText: "New Jersey" }).click();
  expect(page.url()).toContain("state=nj");
  await expect(pipelineSection(page).getByText(SEEDED_PIPELINE_ISSUE)).toBeVisible();

  await page.locator(".rail-filters__item", { hasText: "Texas" }).click();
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


test("a blocked charter's details show what is missing and each url tried", async ({ adminPage: page }) => {
  await page.goto("/issues");
  await page.locator(".rail-filters__item", { hasText: "Source blocked" }).click();

  await pipelineSection(page).getByRole("button", { name: "Details" }).first().click();

  const details = page.locator("issue-details");
  await expect(details.locator("dt", { hasText: "missing" })).toBeVisible();
  await expect(details.locator("dd", { hasText: "charter" }).first()).toBeVisible();
  const tried = details.locator(".issues-page__details-tried li");
  await expect(tried).toHaveCount(1);
  await expect(tried.getByRole("link", { name: BLOCKED_CHARTER_URL })).toHaveAttribute("href", BLOCKED_CHARTER_URL);
  await expect(tried).toContainText("refused us");
});
