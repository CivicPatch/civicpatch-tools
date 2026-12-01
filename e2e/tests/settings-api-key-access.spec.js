/**
 * User story: a maintainer picks a new API key's access from segmented buttons
 *
 * Given I open my API keys
 * Then Agent access is chosen until I pick another
 * When I pick Full, name the key and create it
 * Then the request asks for full access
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
