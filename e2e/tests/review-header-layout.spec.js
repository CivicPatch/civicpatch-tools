/**
 * User story: the review header stays usable while working through a card
 *
 * Given I am reviewing a card
 * Then the title and Approve sit together in a pinned head above the people
 * And the pager sits in the sidebar, apart from the card's own actions
 * And the head stays pinned as I scroll through a long list of people, on a phone too
 *
 * The actions component dissolves (`display: contents`) into the head's flex row, and the head
 * pins by `position: sticky` inside the body column. Neither shows in markup assertions: nesting
 * the head one level deeper silently un-pins it while every other test still passes.
 */

import { test, expect } from "../fixtures/index.js";

const NARROW_VIEWPORT = { width: 375, height: 800 };

async function openFirstCard(page) {
  await page.goto("/overview");
  await page.locator(".review-page__start-btn").click();
  await expect(page.locator(".review-session__jurisdiction")).toContainText("E2E Test City");
}

const positionOf = (page, selector) =>
  page.evaluate(
    (sel) => getComputedStyle(document.querySelector(sel)).position,
    selector,
  );

test.describe("Review header layout", () => {
  test("the title and the actions share the pinned head; the pager is in the sidebar", async ({
    authenticatedPage: page,
  }) => {
    await openFirstCard(page);

    expect(await positionOf(page, ".review-session__head")).toBe("sticky");
    await expect(page.locator(".review-session__head .review-session__actions")).toBeVisible();
    await expect(page.locator(".sectioned__rail .review-session__step-nav")).toBeVisible();

    const title = await page.locator(".review-session__jurisdiction").boundingBox();
    const actions = await page.locator(".review-session__actions").boundingBox();
    // Same line: the actions' top sits within the title's box.
    expect(actions.y).toBeLessThan(title.y + title.height);
  });

  for (const [name, viewport] of [
    ["a wide screen", { width: 1280, height: 300 }],
    ["a phone", NARROW_VIEWPORT],
  ]) {
    test(`the head stays pinned while scrolling a card on ${name}`, async ({
      authenticatedPage: page,
    }) => {
      // Short enough that the seeded card scrolls past the head's own offset.
      await page.setViewportSize(viewport);
      await openFirstCard(page);

      await page.mouse.wheel(0, 2000);

      const after = await page.locator(".review-session__head").boundingBox();
      // Pinned to the top of the viewport, not scrolled away with the content.
      expect(after.y).toBeLessThan(10);
    });
  }
});
