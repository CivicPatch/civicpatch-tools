/**
 * User story: an admin changes someone's role
 *
 * Given I open Users as an admin
 * When I pick a role in someone's row
 * Then a dialog asks me to confirm it, and only then is the role sent
 * And my own row is marked and shows its role as text, with nothing to change it here
 * And the system account holds no role, so it has nothing to pick
 *
 * The user list is the real endpoint with one stub user added, so the list's shape is the real
 * one; setting the role is stubbed, so the backend's handling of it is not covered here.
 */

import { test, expect } from "../fixtures/index.js";

const TARGET = {
  id: "10000000-0000-0000-0000-0000000000aa",
  email: "target@example.com",
  username: "role-target",
  provider: "supabase",
  provider_user_id: "role-target",
  role: "contributors",
  last_login_at: null,
};

test("a role change asks first, then is sent", async ({ adminPage: page }) => {
  await page.route("**/api/admin/users", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({ response, json: { ...body, data: [...body.data, TARGET] } });
  });
  const sent = [];
  await page.route(`**/api/admin/users/${TARGET.id}/role`, (route) => {
    sent.push(route.request().postDataJSON());
    return route.fulfill({ json: { data: { ...TARGET, role: "maintainers" } } });
  });
  await page.goto("/admin/users");

  const roles = page.getByRole("group", { name: `Role of ${TARGET.username}` });
  await expect(roles.getByRole("button", { name: "Contributor" })).toHaveAttribute("aria-pressed", "true");

  await roles.getByRole("button", { name: "Maintainer" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText(`Change ${TARGET.email}'s role`);
  expect(sent).toHaveLength(0);

  await dialog.getByRole("button", { name: "Make maintainer" }).click();
  await expect.poll(() => sent.length).toBe(1);
  await expect(roles.getByRole("button", { name: "Maintainer" })).toHaveAttribute("aria-pressed", "true");
});

test("my own row is marked and shows its role as text", async ({ adminPage: page }) => {
  await page.goto("/admin/users");
  const ownRow = page.locator(".admin-users-table__row--self");
  await expect(ownRow).toHaveCount(1);
  await expect(ownRow).toContainText("admin");
  await expect(ownRow.getByRole("button")).toHaveCount(0);
});

test("the system account has no role to pick", async ({ adminPage: page }) => {
  await page.goto("/admin/users");
  const systemRow = page.locator("tr", { has: page.locator(".admin-users-table__self-tag", { hasText: "system" }) });
  await expect(systemRow).toContainText("no role");
  await expect(systemRow.getByRole("button")).toHaveCount(0);
});
