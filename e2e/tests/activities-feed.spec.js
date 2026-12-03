/**
 * User story: a signed-in user reads the activities feed
 *
 * Given I open activities
 * Then it shows people's lines, and the rail counts each pick
 * When I pick system, or untick a kind
 * Then the feed asks again for just that
 * And a publish folds the rows it changed until I open it
 *
 * The feed and its counts are stubbed, so this checks the client wiring, not the grouping (the
 * query's integration tests cover that), and cannot catch the API changing shape.
 */

import { test, expect } from "../fixtures/index.js";

const LINES_ENDPOINT = /\/api\/v1\/activities\?/;
const COUNTS_ENDPOINT = "**/api/v1/activities/counts?*";

const PUBLISH = {
  id: "changeset-1",
  kind: "publishes",
  summary: "Published review, 2 people added",
  jurisdiction_ocdid: "ocd-jurisdiction/country:us/state:vt/place:georgia/government",
  jurisdiction_name: "Georgia town",
  jurisdiction_path: "ocd-jurisdiction/country:us/state:vt/place:georgia/government",
  author_name: "michelle",
  author_role: "admins",
  is_system: false,
  started_at: "2026-12-02T17:12:00Z",
  ended_at: "2026-12-02T17:12:30Z",
  pull_request_url: null,
  from_run_at: null,
  entries: [
    { id: "a", type: "add_person", summary: "Added Carl Rosenquist", created_at: "2026-12-02T17:12:00Z", changes: null },
    { id: "b", type: "add_person", summary: "Added Tammy Hardy", created_at: "2026-12-02T17:12:00Z", changes: null },
  ],
};

const COUNTS = {
  who: { everyone: 9, people: 4, system: 5, quarantined: 1 },
  kinds: { publishes: 2, edits: 3, scrapes: 0, posts: 1, config: 0, imports: 0 },
};

async function stubFeed(page) {
  const asked = [];
  await page.route(LINES_ENDPOINT, (route) => {
    asked.push(new URL(route.request().url()).searchParams);
    return route.fulfill({ json: { total_items: 1, page: 1, total_pages: 1, data: [PUBLISH] } });
  });
  await page.route(COUNTS_ENDPOINT, (route) => route.fulfill({ json: { data: COUNTS } }));
  return asked;
}

test("opens on people's lines, with each pick counted", async ({ authenticatedPage: page }) => {
  const asked = await stubFeed(page);

  await page.goto("/activities");

  await expect(page.getByRole("radio", { name: "people" })).toBeChecked();
  await expect.poll(() => asked.at(-1)?.get("who")).toBe("people");
  await expect(page.locator(".rail-filters__item", { hasText: "system" })).toContainText("5");
});

test("picking system or unticking a kind asks again for just that", async ({ authenticatedPage: page }) => {
  const asked = await stubFeed(page);
  await page.goto("/activities");
  await expect.poll(() => asked.length).toBeGreaterThan(0);

  await page.locator(".rail-filters__item", { hasText: "system" }).click();
  await expect.poll(() => asked.at(-1)?.get("who")).toBe("system");

  await page.locator(".rail-filters__item", { hasText: "scrapes" }).click();
  await expect.poll(() => asked.at(-1)?.getAll("kinds")).not.toContain("scrapes");
});

test("a publish folds the rows it changed until opened", async ({ authenticatedPage: page }) => {
  await stubFeed(page);
  await page.goto("/activities");

  const fold = page.locator(".activity-lines__fold");
  await expect(fold.getByText("Added Carl Rosenquist")).toBeHidden();

  await fold.getByText("2 changes").click();
  await expect(fold.getByText("Added Carl Rosenquist")).toBeVisible();
});
