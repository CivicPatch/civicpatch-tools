/**
 * Behaviour the style port must not change. Approve and the merge screen's
 * Back and Merge buttons are already asserted by review-approve-wiring.spec.js
 * and review-merge-screen.spec.js; this spec covers opening a pane.
 */

import { test, expect } from "../fixtures/index.js";
import { RECONCILE_CHANGESET_ID } from "../fixtures/db.js";
import { openEditorFor, editorFor } from "./helpers/review-card.js";

test("opening a person's pane shows its editor", async ({
  authenticatedPage: page,
}) => {
  await page.goto(`/review/session?changeset_id=${RECONCILE_CHANGESET_ID}`);
  await openEditorFor(page, "Tom Treasurer");
  await expect(editorFor(page, "Tom Treasurer")).toBeVisible();
});
