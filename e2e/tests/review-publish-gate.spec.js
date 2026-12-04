/**
 * The gate on approving a card: a blocking error stops it, and says what to fix.
 *
 * This is what survives `review-preview.spec.js`, deleted on 2026-09-23. That file opened
 * `<review-preview>`, an element the 2026-09 redesign removed — the overview shows the roster
 * now, and `review-overview.spec.js` covers it. The gate outlived the preview because it was
 * never about it: §9 drives the button from `blockingErrors`, the same function the roster
 * editor's Publish uses.
 *
 * The button's label counts what is wrong; the list under the header names each one, from the
 * same `blockers` as the button, so the two cannot disagree. The roster editor's Publish has
 * the same list.
 */

import { test, expect } from "../fixtures/index.js";
import { RECONCILE_CHANGESET_ID, SCALE_CHANGESET_ID, TWO_BODY_JURISDICTION_OCDID } from "../fixtures/db.js";
import { openEditorFor, editorFor, actionsFor, fieldIn } from "./helpers/review-card.js";

const clearNameOf = async (page, name) => {
  await openEditorFor(page, name);
  const editor = editorFor(page, name);
  await editor.locator(".person-editor__expander").click();
  await fieldIn(editor, "Name").first().locator("input").fill("");
};

test.describe("Publish gating", () => {
  test("a blocking error disables Approve and says what to fix", async ({
    authenticatedPage: page,
  }) => {
    await page.goto(`/review/session?changeset_id=${SCALE_CHANGESET_ID}`);
    await clearNameOf(page, "Sam 02 Scale");

    const approve = page.locator(".review-session__approve-btn");
    await expect(approve).toBeDisabled();
    await expect(approve).toContainText("to fix before approving");
    await expect(approve).toHaveAttribute("title", /Name: Required/);
    // On screen too, for touch and keyboard users the title never reaches.
    await expect(page.locator(".blocker-list li")).toContainText(["Name: Required"]);

    // Save updates is never gated — parking incomplete work is what it is for.
    await expect(page.locator(".review-session__save-btn")).toBeEnabled();
  });

  test("the roster editor lists what blocks Publish on screen", async ({
    maintainerPage: page,
  }) => {
    const people = page.waitForResponse(/\/api\/v1\/people\?/);
    await page.goto(`/${TWO_BODY_JURISDICTION_OCDID}`);
    await people;
    await page.locator(".rail-actions").getByRole("button", { name: "edit", exact: true }).click();
    await page.locator(".rperson").filter({ hasText: "Bo Council-Only" }).click();
    // The roster opens with every field showing; the expander would collapse them.
    const editor = page.locator(".person-editor-inline");
    await fieldIn(editor, "Name").first().locator("input").fill("");

    await expect(page.locator(".roster-pane .btn-primary")).toContainText(
      "to fix before publishing",
    );
    await expect(page.locator(".roster-pane .blocker-list li")).toContainText([
      "Name: Required",
    ]);
  });

  test("a blocker on someone being dropped does not gate publishing", async ({
    authenticatedPage: page,
  }) => {
    await page.goto(`/review/session?changeset_id=${SCALE_CHANGESET_ID}`);
    // Name, because it is the only required scalar: clearing one row of Source urls leaves an
    // empty string rather than an empty list, and the Post field is a picker that cannot be
    // emptied into an error while the derivation still names a post.
    await clearNameOf(page, "Sam 02 Scale");
    await expect(page.locator(".review-session__approve-btn")).toBeDisabled();

    // The card is findable by the fallback the editor renders once the name is gone, which is
    // what lets the name be the blocker here at all.
    await actionsFor(page, "(unnamed)").locator(".person-editor__delete").click();
    await expect(page.locator(".review-session__approve-btn")).toBeEnabled();
  });

  test("a person this scrape did not find never blocks approving", async ({
    authenticatedPage: page,
  }) => {
    await page.goto(`/review/session?changeset_id=${RECONCILE_CHANGESET_ID}`);
    await expect(page.getByText("not in scrape").first()).toBeVisible();

    await expect(page.locator(".review-session__approve-btn")).toBeEnabled();
    await expect(page.locator(".blocker-list")).toHaveCount(0);
  });
});
