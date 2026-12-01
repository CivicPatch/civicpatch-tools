/**
 * User story: reviewing a re-scrape shows what moved, and lets you edit it.
 *
 * Given a previously-scraped jurisdiction with existing people
 * And a proposed set that changes one, adds one, and drops one
 * When I open its review card
 * Then the editor shows each person's changed / added / removed state
 * And only the fields that actually moved
 * And editing one recomputes the card live
 *
 * Rewritten from the people-diff era. That component rendered every field for
 * every person in an `old | copy | new` grid, so its assertions were about the
 * two columns — which value sat on which side, and whether the copy arrow moved
 * one to the other. The editor replaced that with `label | control | was …
 * Restore` and the collapse rule, so the same claims are now made about which
 * rows exist at all and what their trailing annotation says.
 */

import { test, expect } from "../fixtures/index.js";
import { RECONCILE_CHANGESET_ID, RECONCILE_JURISDICTION_OCDID } from "../fixtures/db.js";
import {
  actionsFor,
  editorFor,
  fieldIn,
  openEditorFor,
  showPerson,
} from "./helpers/review-card.js";

const openCard = async (page, name) => {
  await page.goto(`/review/session?changeset_id=${RECONCILE_CHANGESET_ID}`);
  if (name) await openEditorFor(page, name);
};

test.describe("Review reconcile diff (populated)", () => {
  test("shows each person's state, and only the fields that moved", async ({
    authenticatedPage: page,
  }) => {
    await openCard(page, "Maria González");

    // Maria pairs as CHANGED — guards the existing<->new id pairing.
    const maria = editorFor(page, "Maria González");
    await expect(maria).toHaveClass(/person-editor--changed/);

    // The seat moved, the term end moved, a phone was cleared. Nothing else
    // moved, so nothing else is on screen — which the old view could not do,
    // since it rendered all eleven fields regardless.
    //
    // Email is back: `asSourceRecords` emits one source record per address, so "an email was added" is
    // expressible again. It was briefly not, and this list briefly said so.
    //
    // The fourth row is Source urls, and it is not a change: `diff: false` makes
    // it a context field, always visible as the evidence behind the other three
    // and never itself a reason to review.
    //
    // A different fourth row appeared here once before and was a genuine fault:
    // the fixture had division_ocdid null on both sides, which reads `same` to a
    // pure diff but is required, so rule 3 surfaced it. The publish gate then
    // refused to publish the fixture at all, which is how we noticed the data
    // was impossible — resolve_division always returns a division. The fixture
    // now carries one. Naming the rows rather than counting them is what tells
    // those two cases apart.
    await expect(maria.locator(".person-editor__label")).toHaveText([
      "Post",
      "Term end",
      "Email",
      "Phone",
      // No Links row: `with_fallback_url` used to copy `source_urls[0]` into a person's empty
      // `urls`, which made Links read as added on every such person. Deleted 2026-09-06 — the
      // difference it showed was one it had invented.
      "Source urls *",
    ]);

    // The post is picked, not typed, so it reads differently from every other field: the
    // selected option is the post the derivation chose, and it says that post does not exist
    // yet.
    const post = fieldIn(maria, "Post");
    // An office is picked as a role *and* a division, so the field carries two pickers. This
    // asserted a single option reading "Council Member — new post"; the picker says the role
    // plainly and marks the division "(New)" where no post pairs the two yet, which is the
    // same claim about the same combination.
    // The label is the role's own, from the place's law else the config, which names it "Member".
    await expect(post.getByRole("button", { name: /^Role:/ })).toHaveText("Member");
    // And it says the post does not exist yet. At-large is the division select's first option
    // and its default, and until 2026-09-24 it was the only one carrying no "(New)" — so the
    // commonest way to mint a post was the one that said nothing about minting it. This
    // asserted only /At-Large/, which is what let that through. Was the plan's §20.
    await expect(post.getByRole("button", { name: /^Division:/ })).toHaveText(
      /At-Large \(New\)/,
    );

    // Both ends of the move, in the issue rather than a `was` annotation. The Post row has no
    // diff to show — `post_id` is the reviewer's pick and is null on both sides until they make
    // one — so the issue is what surfaces the row and what says where she came from.
    await expect(post.locator(".person-editor__was")).toHaveCount(0);
    // Beside a New post issue: nobody holds the Member post here yet.
    await expect(
      post.locator(".person-editor__issue").filter({ hasText: "Moved from Mayor to Member" }),
    ).toHaveCount(1);

    // A scalar that did move carries the old value as a trailing annotation rather than a
    // second column.
    const term = fieldIn(maria, "Term end");
    await expect(term.locator(".person-editor__was")).toContainText("was 2025");

    // Added-only and removed-only people each get their own editor. Switched into rather
    // than asserted alongside Maria's: since the heads merged the modal shows one person at
    // a time, so two editors are never on screen together.
    await showPerson(page, "Tom Treasurer");
    await expect(editorFor(page, "Tom Treasurer")).toHaveClass(
      /person-editor--added/,
    );
    await showPerson(page, "Bob Clerk");
    await expect(editorFor(page, "Bob Clerk")).toHaveClass(
      /person-editor--removed/,
    );
  });

  test("picking a role with no post yet still registers as a change", async ({
    authenticatedPage: page,
  }) => {
    // 2026-09-24: `handleRole` emitted a pick only when an at-large post for that role already
    // existed. Mayor had one and worked; a role that had to be minted selected and then did
    // nothing — no pick, nothing dirty, no Save — and the reviewer could not complete it,
    // because the line above had just set the division to At-Large and a <select> fires no
    // change event for the value it already shows.
    await openCard(page, "Maria González");
    const post = fieldIn(editorFor(page, "Maria González"), "Post");
    await post.getByRole("button", { name: /^Role:/ }).click();
    // Not the current pick: picking it again is no change, as with a select.
    const unheld = post
      .getByRole("option", { selected: false })
      .filter({ hasNotText: "Council Member" })
      .first();

    await unheld.click();

    await expect(page.locator(".review-session__save-btn")).toBeVisible();
  });

  test("a person the scrape dropped is one decision, not a column of dashes", async ({
    authenticatedPage: page,
  }) => {
    await openCard(page, "Bob Clerk");

    // The old view rendered their every field as `old (struck) → "—"`. §5 says
    // the card is one decision, so the fields collapse behind an expander.
    const bob = editorFor(page, "Bob Clerk");
    await expect(bob.locator(".person-editor__banner-title")).toContainText(
      "Not found in this scrape",
    );
    await expect(bob.locator(".person-editor__field")).toHaveCount(0);
    await expect(
      actionsFor(page, "Bob Clerk").locator(".person-editor__restore-person"),
    ).toBeVisible();
  });

  test("editing recomputes the card live", async ({
    authenticatedPage: page,
  }) => {
    await openCard(page, "Maria González");
    const maria = editorFor(page, "Maria González");
    const term = fieldIn(maria, "Term end");

    // Setting Term end back to its old value clears the change: the `was`
    // annotation has nothing left to say and goes away. The row itself stays —
    // fields never leave a card once shown (§2.1).
    await term.locator("input").first().fill("2025");
    await expect(term.locator(".person-editor__was")).toHaveCount(0);
    await expect(maria.locator(".person-editor__field")).toHaveCount(5);
  });

  test("Restore puts the old value back", async ({
    authenticatedPage: page,
  }) => {
    await openCard(page, "Maria González");
    const term = fieldIn(editorFor(page, "Maria González"), "Term end");

    // Replaces the old copy-arrow: same claim — one click moves the old value
    // into the control — in the shape the editor uses.
    await term.locator(".person-editor__restore").click();
    await expect(term.locator("input").first()).toHaveValue("2025");
  });

  test("dates are edited through Year / Month / Day, which cannot be malformed", async ({
    authenticatedPage: page,
  }) => {
    await openCard(page, "Maria González");
    const maria = editorFor(page, "Maria González");

    // Term start is "2021" on both sides, so the collapse rule hides it — the
    // expander is how you reach a field that did not move.
    await maria.locator(".person-editor__expander").click();
    const termStart = fieldIn(maria, "Term start").first();

    await expect(termStart.locator(".field-control__date-year")).toHaveValue(
      "2021",
    );
    // Each select is named for the field it belongs to, not the part alone — a
    // card holds several dates, and a bare "Month" would not say whose.
    const month = termStart.locator('select[aria-label="Term start month"]');
    const day = termStart.locator('select[aria-label="Term start day"]');
    await expect(month).toHaveValue("");
    await expect(day).toBeDisabled();

    // Picking a month round-trips to "2021-03" and the field starts saying so.
    await month.selectOption("03");
    await expect(termStart.locator(".person-editor__was")).toContainText(
      "was 2021",
    );
    await expect(day).toBeEnabled();

    // Clearing the month drops back to the bare year, and takes any day with it.
    await day.selectOption("15");
    await month.selectOption("");
    await expect(day).toBeDisabled();
    await expect(day).toHaveValue("");
  });

  test("merges an added person into the record the scrape didn't find", async ({
    authenticatedPage: page,
  }) => {
    await openCard(page, "Tom Treasurer");

    await showPerson(page, "Tom Treasurer");
    await expect(editorFor(page, "Tom Treasurer")).toHaveClass(
      /person-editor--added/,
    );
    await showPerson(page, "Bob Clerk");
    await expect(editorFor(page, "Bob Clerk")).toHaveClass(
      /person-editor--removed/,
    );
    await showPerson(page, "Tom Treasurer");

    // Step 1 is in place on the editor: the button opens the other people on this
    // card, and picking one opens the picker on that pair.
    const tom = editorFor(page, "Tom Treasurer");
    await actionsFor(page, "Tom Treasurer")
      .locator(".person-editor__merge")
      .click();
    await tom
      .locator(".person-editor__merge-faces .review-face", {
        hasText: "Bob Clerk",
      })
      .click();

    // Bob survives, because his is the id the database already has — the commit
    // is worded in his direction even though the scrape's values win by default.
    // The commit button lives in the dialog footer now, not inside the merge confirm:
    // inline actions scrolled out of reach on a long field list.
    await page
      .locator(".review-modal__foot button", {
        hasText: "Merge into Bob Clerk",
      })
      .click();

    // Bob's own editor is gone; the pair is a single CHANGED person.
    await expect(editorFor(page, "Bob Clerk")).toHaveCount(0);
    const linked = editorFor(page, "Tom Treasurer");
    await expect(linked).toHaveClass(/person-editor--changed/);

    // The old name is folded into other_names so the next scrape matches, and
    // the name field now says what it was.
    await expect(
      fieldIn(linked, "Name").locator(".person-editor__was"),
    ).toContainText("was Bob Clerk");
    await expect(
      fieldIn(linked, "Other names").locator("input").first(),
    ).toHaveValue("Bob Clerk");
  });

  // Stubbed: no spec seeds claims. Keyed by the published ids the real people endpoint returns.
  test("a published claim shows its lock in review", async ({
    authenticatedPage: page,
  }) => {
    await page.route("**/api/v1/people/claims?*", async (route) => {
      const published = await page.request.get(
        `/api/v1/people?jurisdiction_ocdid=${RECONCILE_JURISDICTION_OCDID}`,
      );
      const { data: people } = await published.json();
      const claims = Object.fromEntries(
        people.map((person) => [
          person.id,
          [
            {
              field_path: "name",
              kind: "accept",
              value: person.name,
              created_at: "2026-01-01T00:00:00Z",
              created_by_name: "E2E Reviewer",
            },
          ],
        ]),
      );
      await route.fulfill({ json: { data: claims } });
    });
    await openCard(page, "Maria González");

    const maria = editorFor(page, "Maria González");
    await maria.locator(".person-editor__expander").click();
    const toggle = fieldIn(maria, "Name").locator(".person-editor__claims-toggle");
    await toggle.click();
    await expect(fieldIn(maria, "Name").locator(".person-editor__claims-list")).toContainText(
      "accepted Maria González",
    );
  });
});
