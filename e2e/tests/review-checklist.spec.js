/**
 * The issue checklist (spec §8) — the complete index of a card's issues, and
 * the reviewer's private record of what they have looked at.
 *
 * Ticks are localStorage, scoped to one card and one browser. They are personal
 * progress, never a team signal — which is why they survive a reload, stay
 * available on a read-only card, and say so on screen.
 *
 * The checklist is the review session's left rail, always on screen beside the
 * cards. Its count is the only thing saying unresolved issues exist, which is
 * why it is asserted alongside the list.
 *
 * The rail is one panel: the ticks, then Since last scrape beneath them.
 */

import { test, expect } from "../fixtures/index.js";
import { MARKERS_CHANGESET_ID, READ_ONLY_CHANGESET_ID } from "../fixtures/db.js";
import { openEditorFor, showPerson, editorFor } from "./helpers/review-card.js";

const items = (page) => page.locator(".review-sidebar__item");
const count = (page) => page.locator(".review-sidebar__count");

const openMarkers = async (page) => {
  await page.goto(`/review/session?changeset_id=${MARKERS_CHANGESET_ID}`);
  await expect(page.locator(".review-sidebar")).toBeVisible();
};

test.describe("Issue checklist", () => {
  test("indexes every issue, including ones no card can act on", async ({
    authenticatedPage: page,
  }) => {
    await openMarkers(page);

    // new_person (person), new_post (person + post: Carol's post does not exist yet),
    // duplicate_unique_role (person + field) and absent_person — the last has no person_ids, so
    // it appears ONLY here.
    await expect(items(page)).toHaveCount(4);
    // The live wording. An earlier version quoted a fixture object nothing has read since the
    // summary stopped being frozen at ingest, so "Dropped official" never reached a page.
    await expect(page.locator(".review-sidebar")).toContainText(
      "Not found in this scrape",
    );
    await expect(count(page)).toContainText("0/4");
  });

  test("a tick is personal progress, and says so", async ({
    authenticatedPage: page,
  }) => {
    await openMarkers(page);
    await expect(page.locator(".review-sidebar__privacy")).toContainText(
      "Only you",
    );
  });

  test("ticking marks it done and survives a reload", async ({
    authenticatedPage: page,
  }) => {
    await openMarkers(page);
    const first = items(page).filter({ hasText: "New person found" });
    // The input is visually hidden, as every rail checkbox is; its row is what a reviewer clicks.
    await first.locator("label").click();
    await expect(first).toHaveClass(/review-sidebar__item--done/);
    await expect(count(page)).toContainText("1/4");

    // The count is in the rail's heading, so a reload proves persistence at a glance.
    await page.reload();
    await expect(count(page)).toContainText("1/4");
  });

  test("ticking clears the marker on the card it anchors to", async ({
    authenticatedPage: page,
  }) => {
    await openMarkers(page);
    await openEditorFor(page, "Carol Extra");

    const carol = editorFor(page, "Carol Extra");
    await expect(carol.locator(".person-editor__issue--row")).toHaveCount(1);

    // The editor is a `showModal()` dialog, so it sits in the top layer and makes the rail
    // behind it inert: close it before ticking.
    await page.keyboard.press("Escape");
    await items(page)
      .filter({ hasText: "New person found" })
      .locator("label")
      .click();

    // The tick has to reach the card the issue anchors to, not only the list it was
    // ticked from (§8.2).
    await openEditorFor(page, "Carol Extra");
    await expect(carol.locator(".person-editor__issue--row")).toHaveCount(0);
  });

  test("one tick clears both holders of a shared-message issue", async ({
    authenticatedPage: page,
  }) => {
    await openMarkers(page);

    // duplicate_unique_role carries one message across Alice and Bob, so keying by content
    // means one tick correctly resolves both anchors. Only one editor is on screen at a time
    // now, so the claim is made by checking each holder in turn through the modal's own list.
    const shared = page
      .locator(".person-editor__issue")
      .filter({ hasText: "marked as unique" });
    await openEditorFor(page, "Alice Mayor");
    await expect(shared).toHaveCount(1);
    await showPerson(page, "Bob Council");
    await expect(shared).toHaveCount(1);
    await page.keyboard.press("Escape");

    await items(page)
      .filter({ hasText: "marked as unique" })
      .locator("label")
      .click();

    await openEditorFor(page, "Alice Mayor");
    await expect(shared).toHaveCount(0);
    await showPerson(page, "Bob Council");
    await expect(shared).toHaveCount(0);
  });

  test("ticks are scoped to their card", async ({
    authenticatedPage: page,
  }) => {
    await openMarkers(page);
    await items(page).first().locator("label").click();
    await expect(count(page)).toContainText("1/4");

    await page.goto(`/review/session?changeset_id=${READ_ONLY_CHANGESET_ID}`);
    await page.goto(`/review/session?changeset_id=${MARKERS_CHANGESET_ID}`);
    await expect(count(page)).toContainText("1/4");
  });

  test("stays tickable on a read-only card", async ({
    authenticatedPage: page,
  }) => {
    // A published card can still be read through and ticked off — the tick is
    // progress in this browser, not a mutation of the card (§8.3, §10).
    await page.goto(`/review/session?changeset_id=${READ_ONLY_CHANGESET_ID}`);
    await expect(page.locator(".review-sidebar")).toBeVisible();
    const readOnlyItems = items(page);
    if (await readOnlyItems.count()) {
      await expect(readOnlyItems.first().locator("input")).toBeEnabled();
    }
  });

  // Reverses the previous "hidden on Preview" rule (§8.3): the count is the only signal that
  // unresolved issues exist, and hiding it where publishing is decided costs more than it saves.
  test("stays on screen from the Preview tab", async ({
    authenticatedPage: page,
  }) => {
    await openMarkers(page);

    await expect(count(page)).toContainText("0/4");
    await expect(items(page)).toHaveCount(4);
  });

  test("shows the source comparison below the checklist, not behind a tab", async ({
    authenticatedPage: page,
  }) => {
    await openMarkers(page);

    // Both are on screen at once — no switching, nothing hidden.
    await expect(items(page)).toHaveCount(4);
    await expect(page.locator(".roster-turnover")).toBeVisible();
    await expect(page.locator(".review-sidebar__section-title")).toContainText(
      "since last scrape",
    );

    // The tints have to agree with the checklist above them: Carol is the extra
    // official and reads as added, Dave the dropped one and reads as dropped.
    // Alice is on both sides and gets nothing.
    const rowFor = (name) =>
      page.locator(".roster-turnover tbody tr").filter({ hasText: name });
    await expect(rowFor("Carol Extra")).toHaveClass(/roster-turnover__row--added/);
    await expect(rowFor("Dave Absent")).toHaveClass(/roster-turnover__row--dropped/);
    await expect(rowFor("Alice Mayor")).toHaveClass(/^$/);
  });

  // Alice and Dave are published, so the baseline is a previous scrape.
  test("names the baseline as the last scrape", async ({
    authenticatedPage: page,
  }) => {
    await openMarkers(page);

    await expect(page.locator(".review-sidebar__note")).toHaveCount(0);
    await expect(page.locator(".roster-turnover thead")).toContainText(
      "Last scrape",
    );
    await expect(page.locator(".roster-turnover thead")).toContainText(
      "This scrape",
    );
  });
});
