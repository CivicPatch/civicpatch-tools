/**
 * Merge is the review modal's other screen, not a second dialog.
 */

import { test, expect } from "../fixtures/index.js";
import { RECONCILE_CHANGESET_ID, SHAPES_CHANGESET_ID, SHAPES_SCHOOL_BOARD } from "../fixtures/db.js";
import { actionsFor, openEditorFor, editorFor, openOverview, rowFor } from "./helpers/review-card.js";

test("merge is a screen in one modal, not a second dialog", async ({
  authenticatedPage: page,
}) => {
  // Tall and wide enough for the mux layout, whose rules once hid every dialog footer.
  await page.setViewportSize({ width: 1500, height: 900 });
  await page.goto(`/review/session?changeset_id=${RECONCILE_CHANGESET_ID}`);
  await openEditorFor(page, "Tom Treasurer");

  const tom = editorFor(page, "Tom Treasurer");
  await actionsFor(page, "Tom Treasurer")
    .locator(".person-editor__merge")
    .click();
  await tom
    .locator(".person-editor__merge-faces .review-face", {
      hasText: "Bob Clerk",
    })
    .click();

  await expect(page.locator(".merge-confirm")).toBeVisible();
  // The whole point: one dialog, never two stacked.
  await expect(page.locator("dialog[open]")).toHaveCount(1);
  // The footer is merge's while merging: its own actions, and none of the person
  // screen's. This asserted the footer was absent entirely, which was true when
  // merge drew its actions inline — they moved into the footer so they cannot
  // scroll out of reach.
  const foot = page.locator(".review-modal__foot");
  await expect(foot.getByRole("button", { name: /Merge into/ })).toBeVisible();
  await expect(foot).not.toContainText("Revert this person");
  await expect(foot).not.toContainText("Done");

  // Back returns to the person the merge started from — the modal never closed.
  await page.locator(".merge-confirm__back").click();
  await expect(page.locator(".merge-confirm")).toHaveCount(0);
  await expect(page.locator("dialog[open]")).toHaveCount(1);
  await expect(page.locator(".review-modal__head")).toContainText(
    "Tom Treasurer",
  );
  await expect(page.locator(".review-modal__foot")).toContainText("Done");
});

test("the merge screen shows a photo as an image, not its url", async ({
  authenticatedPage: page,
}) => {
  await page.goto(`/review/session?changeset_id=${RECONCILE_CHANGESET_ID}`);
  await openEditorFor(page, "Maria González");
  await actionsFor(page, "Maria González").locator(".person-editor__merge").click();
  await editorFor(page, "Maria González")
    .locator(".person-editor__merge-faces .review-face")
    .first()
    .click();

  const confirm = page.locator(".merge-confirm");
  await expect(confirm).toBeVisible();
  await expect(confirm.locator("person-image").first()).toBeVisible();
  await expect(confirm).not.toContainText("https://nh.gov/maria.jpg");
});

test("a person merged away across organizations says who absorbed them, not that they left", async ({
  authenticatedPage: page,
}) => {
  await page.goto(`/review/session?changeset_id=${SHAPES_CHANGESET_ID}`);
  await openEditorFor(page, "Cy Council");
  await actionsFor(page, "Cy Council").locator(".person-editor__merge").click();
  await page.locator(".person-editor__merge-faces .review-face", { hasText: "Di Board" }).click();
  await page.getByRole("button", { name: /Merge into/ }).click();
  await openOverview(page);

  await expect(rowFor(page, "Di Board").locator(".review-row__badge")).toHaveText("Merged into Cy Council");
  // Di merged rather than left, so her school board is not one the scrape found empty.
  const board = page.locator("review-overview .review-overview__organization", { hasText: SHAPES_SCHOOL_BOARD });
  await expect(board.locator(".pane__title")).not.toContainText("nothing here changes");
  // Ada's dropped School Board row and Eve depart; Di merged rather than left.
  await expect(page.locator(".review-overview__tally")).toContainText("2 not in scrape");
});
