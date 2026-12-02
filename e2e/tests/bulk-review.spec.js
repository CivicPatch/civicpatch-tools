/**
 * User story: a contributor decides several review cards at once
 *
 * Given changesets are waiting in New Jersey
 * When I open bulk review for New Jersey
 * Then each jurisdiction is one card whose head names it, says what changed and links to its review
 * And the rail lists the states with something waiting, New Jersey picked
 * And Publish stays off until a card is picked
 *
 * Seeded, not stubbed: the queue and the state rollup answer from the e2e database. Publishing is
 * not exercised; it writes to the shared database.
 */

import { test, expect } from "../fixtures/index.js";

const PAGE = "/bulk-review?state=nj";

test("each jurisdiction is one card with its tally and a link to its review", async ({
  authenticatedPage: page,
}) => {
  await page.goto(PAGE);
  const card = page.locator(".bulk-review__card").first();
  await expect(card).toBeVisible();

  await expect(card.locator(".bulk-review__card-header .review-row__badge").first()).toContainText(/\d+ /);
  await expect(card.getByRole("link", { name: "open in review" })).toHaveAttribute(
    "href",
    /\/review\/session\?.*changeset_id=/,
  );
  // The organizations inside are headings, not a second pane frame.
  await expect(card.locator(".pane").first()).toHaveCSS("border-top-width", "0px");
});

test("the rail lists the waiting states with New Jersey picked", async ({
  authenticatedPage: page,
}) => {
  await page.goto(PAGE);
  const newJersey = page.locator(".secnav").getByRole("link", { name: /New Jersey/ });
  await expect(newJersey).toHaveAttribute("aria-current", "true");
  await expect(newJersey.locator(".secnav__count")).toHaveText(/^\d+$/);
});

test("Publish stays off until a card is picked", async ({ authenticatedPage: page }) => {
  await page.goto(PAGE);
  const publish = page.getByRole("button", { name: "Publish" }).first();
  await expect(publish).toBeDisabled();

  await page.locator(".bulk-review__card input[type=checkbox]").first().check();
  await expect(publish).toBeEnabled();
});
