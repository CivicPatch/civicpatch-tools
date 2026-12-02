/**
 * User story: a maintainer deletes a post nobody holds, from Manage organizations
 *
 * Given I open Manage organizations on a jurisdiction
 * When I click Delete on a post nobody holds
 * Then a confirm popup asks first, and a click on its scrim cancels without deleting
 * And confirming sends the delete for that post
 *
 * The organizations list and the delete are stubbed: this checks the client wiring, not the
 * deletion itself (the backend's own tests cover that), and cannot catch the API changing shape.
 */

import { test, expect } from "../fixtures/index.js";
import { TEST_JURISDICTION_OCDID } from "../fixtures/db.js";

const JURISDICTION_PAGE = `/${TEST_JURISDICTION_OCDID}`;
const ORGANIZATIONS_ENDPOINT = "**/api/v1/organizations/**";
const POST_ENDPOINT = "**/api/v1/posts/**";

const ORG_ID = "o1";
const post = (id, label, holders) => ({
  id,
  organization_id: ORG_ID,
  role_id: "r1",
  role_label: label,
  division_ocdid: "d1",
  label,
  meta_headcount: 1,
  holder_names: holders,
});
const ORGANIZATIONS = [
  {
    id: ORG_ID,
    name: "Town Council",
    url: null,
    sort_order: 0,
    meta_is_default: true,
    posts: [post("p1", "Clerk", []), post("p2", "Mayor", ["Jane Doe"])],
  },
];

async function openDeleteConfirm(page) {
  await page.route(ORGANIZATIONS_ENDPOINT, (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ data: { organizations: ORGANIZATIONS } }),
    }),
  );
  await page.goto(JURISDICTION_PAGE);
  await page.getByRole("button", { name: "Manage organizations" }).click();
  await page.getByRole("button", { name: "Delete Clerk" }).click();
  const confirm = page.getByRole("dialog", { name: "Delete Clerk?" });
  await expect(confirm).toBeVisible();
  return confirm;
}

test("a click on the scrim cancels without deleting", async ({ maintainerPage: page }) => {
  const deletes = [];
  await page.route(POST_ENDPOINT, (route) => {
    deletes.push(route.request().url());
    return route.fulfill({ status: 200, contentType: "application/json", body: "{}" });
  });

  const confirm = await openDeleteConfirm(page);
  await page.mouse.click(5, 5);

  await expect(confirm).toHaveCount(0);
  await expect(page.getByRole("dialog", { name: "Manage organizations" })).toBeVisible();
  expect(deletes).toEqual([]);
});

test("confirming deletes that post", async ({ maintainerPage: page }) => {
  let deleted = null;
  await page.route(POST_ENDPOINT, (route) => {
    deleted = { method: route.request().method(), url: route.request().url() };
    return route.fulfill({ status: 200, contentType: "application/json", body: "{}" });
  });

  const confirm = await openDeleteConfirm(page);
  await confirm.getByRole("button", { name: "Delete" }).click();

  await expect.poll(() => deleted).not.toBeNull();
  expect(deleted.method).toBe("DELETE");
  expect(new URL(deleted.url).pathname).toBe("/api/v1/posts/p1");
});
