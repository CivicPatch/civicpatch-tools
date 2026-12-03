/**
 * User story: a maintainer makes an API key from the Connect page
 *
 * Given I open API keys
 * Then agent access is picked until I pick another
 * When I pick full, say what it is for and create it
 * Then the request asks for full access
 * And a new key opens as the first row, with copy fields for it and its shell line
 * And making an agent key from an agent's first step fills it into that agent's steps
 *
 * The create is stubbed, so this checks the client wiring, not key creation (the backend's own
 * tests cover that), and cannot catch the API changing shape.
 */

import { test, expect } from "../fixtures/index.js";

const CREATE_ENDPOINT = "**/api/v1/api_keys";

test("picking full sends full access", async ({ maintainerPage: page }) => {
  let body = null;
  await page.route(CREATE_ENDPOINT, (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    body = route.request().postDataJSON();
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ data: { api_key: "cp_test", scope: "full" } }),
    });
  });

  await page.goto("/connect?view=keys");
  const access = page.getByRole("group", { name: "Access" });
  const agent = access.getByRole("button", { name: "agent" });
  const full = access.getByRole("button", { name: "full" });
  await expect(agent).toHaveAttribute("aria-pressed", "true");

  await full.click();
  await expect(full).toHaveAttribute("aria-pressed", "true");
  await expect(agent).toHaveAttribute("aria-pressed", "false");

  await page.getByLabel("Used for").fill("laptop");
  await page.getByRole("button", { name: "Create key" }).click();

  await expect.poll(() => body).not.toBeNull();
  expect(body).toEqual({ label: "laptop", scope: "full" });
});

test("a new key comes first, with copy fields for it and its shell line", async ({
  maintainerPage: page,
}) => {
  const SECRET = "cp_test_newk";
  const older = { id: 1, suffix: "oldk", scope: "agent", label: "old laptop", created_at: "2026-10-01T00:00:00Z", revoked_at: null, last_used_at: null };
  const newer = { id: 2, suffix: "newk", scope: "agent", label: "desktop", created_at: "2026-12-01T00:00:00Z", revoked_at: null, last_used_at: null };
  let created = false;
  await page.route(CREATE_ENDPOINT, (route) => {
    if (route.request().method() === "POST") {
      created = true;
      // The create answers with the key at the top level (routers/api/api_keys.py), not under `data`.
      return route.fulfill({ json: { api_key: SECRET, scope: "agent" } });
    }
    // The real list has no order guarantee: the older key first proves the page moves the new one.
    return route.fulfill({ json: { data: created ? [older, newer] : [older] } });
  });

  await page.goto("/connect?view=keys");
  await page.getByLabel("Used for").fill("desktop");
  await page.getByRole("button", { name: "Create key" }).click();

  const rows = page.locator(".api-keys__table tbody tr");
  await expect(rows.first()).toContainText("newk");
  const detail = page.getByRole("region", { name: "New key" });
  await expect(detail.getByText(`export CIVICPATCH_API_KEY=${SECRET}`)).toBeVisible();
  for (const label of ["key", "shell profile"]) {
    const field = detail.locator(".connect-field").filter({ has: page.locator(".connect-field__head", { hasText: label }) });
    await expect(field.first().getByRole("button", { name: "copy" })).toBeVisible();
  }
});

test("an agent key made in an agent's first step fills in its steps", async ({ maintainerPage: page }) => {
  const SECRET = "cp_test_agent";
  await page.route(CREATE_ENDPOINT, (route) => {
    if (route.request().method() === "POST") return route.fulfill({ json: { api_key: SECRET, scope: "agent" } });
    return route.fulfill({ json: { data: [] } });
  });

  await page.goto("/connect?view=claude-code");
  await page.getByLabel("Used for").fill("laptop");
  await page.getByRole("button", { name: "Create key" }).click();

  await expect(page.locator(".connect-steps").getByText(`export CIVICPATCH_API_KEY=${SECRET}`).first()).toBeVisible();
});
