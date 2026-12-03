/**
 * User story: when the session has no further PRs to claim, the Next button
 * must be visibly disabled so the user can't fall through to a silent
 * "session ended" with no explanation.
 *
 * Repro target: TX fixture seeds exactly 1 open PR. After clicking Start,
 * the card loads and `has_next` is false — the Next button must reflect that.
 */

import { test, expect } from "../fixtures/index.js";

test.describe("Review session — Next button disabled", () => {
  test("Next button is disabled when only one PR is available in the session", async ({ authenticatedPage: page }) => {
    // Switch to TX (seed has exactly 1 open PR there). This used to pick the state from a
    // `.nav-state-selector` in the nav; that control is gone, and the landing page reads the
    // state from its own `?state=` parameter (`review-routes.ts`'s `landingUrl`), falling back
    // to the stored default.
    await page.goto("/overview?state=tx");

    // Start the session and confirm the lone TX card loaded
    await page.locator(".review-page__start-btn").click();
    // The jurisdiction link specifically: the name also appears in the row, the issue list and
    // the source table, so a bare text match is ambiguous now the checklist renders.
    await expect(page.locator(".review-session__jurisdiction")).toContainText("E2E TX City");

    // With only one PR in the pool, `has_next` from the navigate response is
    // false and the Next button must be rendered with the disabled attribute.
    await expect(page.locator(".review-session__next-btn")).toBeDisabled();
  });
});
