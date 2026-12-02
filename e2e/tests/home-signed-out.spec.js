/**
 * User story: a visitor, not signed in, sees how far each state has got.
 *
 * Given the seeded NJ fixtures and no session
 * When I open home and click New Jersey's percent
 * Then a popover shows New Jersey's counts and a link to browse it, and Escape closes it
 *
 * The grouping and the arithmetic are unit-tested (tests/state-regions.test.ts); this covers the wiring.
 */

import { test, expect } from "../fixtures/index.js";

test.describe("Signed-out home", () => {
  test("a state's percent opens its numbers", async ({ page, dbFixtures }) => {
    await page.goto("/");
    const share = page.getByRole("button", { name: /^New Jersey: \d+% of places checked/ });
    await share.click();

    const numbers = page.locator("#state-numbers-nj");
    await expect(numbers).toBeVisible();
    await expect(numbers).toContainText("never checked");
    await expect(numbers.getByRole("link", { name: /browse New Jersey/ })).toHaveAttribute("href", "/nj");

    await page.keyboard.press("Escape");
    await expect(numbers).toBeHidden();
  });

  test("an untracked state is plain text", async ({ page, dbFixtures }) => {
    await page.goto("/");
    await expect(page.locator(".state-regions__state--untracked", { hasText: "Wyoming" })).toBeVisible();
  });
});
