/**
 * User story: a maintainer picks a new API key's access from segmented buttons
 *
 * Given I open my API keys
 * Then Agent access is chosen until I pick another
 * When I pick Full, name the key and create it
 * Then the request asks for full access
 * And a new agent key opens as the first row, with copy boxes and its agent setup inside
 *
 * The create is stubbed, so this checks the client wiring, not key creation (the backend's own
 * tests cover that), and cannot catch the API changing shape.
 */

import { test, expect } from "../fixtures/index.js";

const CREATE_ENDPOINT = "**/api/v1/api_keys";

test("picking Full sends full access", async ({ maintainerPage: page }) => {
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

  await page.goto("/settings/api-keys");
  const access = page.getByRole("group", { name: "Access" });
  const agent = access.getByRole("button", { name: /^Agent/ });
  const full = access.getByRole("button", { name: /^Full/ });
  await expect(agent).toHaveAttribute("aria-pressed", "true");

  await full.click();
  await expect(full).toHaveAttribute("aria-pressed", "true");
  await expect(agent).toHaveAttribute("aria-pressed", "false");

  await page.getByLabel("What is it for?").fill("laptop");
  await page.getByRole("button", { name: "Create key" }).click();

  await expect.poll(() => body).not.toBeNull();
  expect(body).toEqual({ label: "laptop", scope: "full" });
});

test("a new agent key comes first, with copy boxes and the agent setup inside", async ({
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

  await page.goto("/settings/api-keys");
  await page.getByLabel("What is it for?").fill("desktop");
  await page.getByRole("button", { name: "Create key" }).click();

  const rows = page.locator(".api-keys__table tbody tr");
  await expect(rows.first()).toContainText("newk");
  const detail = page.getByRole("region", { name: "New key" });
  await expect(detail.getByText(`export CIVICPATCH_API_KEY=${SECRET}`)).toBeVisible();
  for (const box of ["Key", "Shell profile"]) {
    const label = page.locator(".api-keys__field-label").getByText(box, { exact: true });
    await expect(detail.locator(".api-keys__field").filter({ has: label }).getByRole("button", { name: "Copy" })).toBeVisible();
  }
  await expect(detail.getByRole("group", { name: "Agent" }).getByRole("button", { name: "Claude Code" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "ChatGPT" })).toBeVisible();
});
