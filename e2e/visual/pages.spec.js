/**
 * Visual regression baselines.
 *
 * The behaviour suite in ../tests asserts what the app *does*; it would stay
 * green through a completely broken restyle. This asserts what the app *looks
 * like*, so that removing Pico can be verified rather than eyeballed.
 *
 * It is not a test of correctness — a diff here means "something moved", and
 * whether that is a bug or the point is for the reader to say. During the Pico
 * removal the answer is always "bug": every step is supposed to change nothing.
 *
 * Run:     mise run visual
 * Accept:  mise run visual-update   (only when a change is intended)
 */

import { test, expect } from "./fixtures.js";
import { SCALE_CHANGESET_ID, READ_ONLY_CHANGESET_ID, ROSTER_COMPARISON_RUN_ID } from "../fixtures/db.js";

// Both modes, at a desktop and a phone width.
const MODES = ["light", "dark"];
const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "390", width: 390, height: 844 },
];


// Every page a reviewer or maintainer can land on. Blog and login are included
// because styles.css spends 511 lines on them — they are the most Pico-exposed
// surfaces in the app and the easiest to regress unnoticed.
const PAGES = [
  { name: "home", path: "/" },
  { name: "login", path: "/login" },
  { name: "bulk-review", path: "/bulk-review" },
  { name: "review-landing", path: "/overview?state=nj" },
  // One page since the view tabs went: the roster, then Preview as a section under it.
  {
    name: "review-session",
    path: `/review/session?changeset_id=${SCALE_CHANGESET_ID}`,
  },
  {
    name: "review-read-only",
    path: `/review/session?changeset_id=${READ_ONLY_CHANGESET_ID}`,
  },
  // The person-edit modal. Like the config editor it only exists after a click,
  // and several UX changes target it — without this capture they are unverifiable.
  {
    name: "review-modal",
    path: `/review/session?changeset_id=${SCALE_CHANGESET_ID}`,
    open: async (page) => {
      await page.locator("review-overview .rperson .pc-name").first().click();
      await page.locator(".person-editor-inline").first().waitFor();
    },
  },
  { name: "issues", path: "/issues/pipeline", role: "admin" },
  { name: "reported-issues", path: "/issues/reported", role: "admin" },
  // The config editor is rendered on the roles page, so the capture is that page.
  { name: "issues-config-editor", path: "/roles", role: "admin" },
  { name: "activity", path: "/activities" },
  // Maintainer, so the capture includes the scrape control the page carries; a default-role
  // reader sees the same page without it.
  {
    name: "changesets",
    path: "/activities/calendar",
    role: "maintainer",
  },
  { name: "connect", path: "/connect", role: "maintainer" },
  { name: "roles", path: "/roles", role: "maintainer" },
  { name: "localities", path: "/nj" },
  // The jurisdiction detail page is the catch-all route, reached by its ocdid.
  // It is the largest surface the baseline was missing, and the only place
  // edit-people renders.
  {
    name: "jurisdiction",
    path: "/ocd-jurisdiction/country:us/state:nj/place:e2e_test/government",
    role: "maintainer",
  },
  { name: "blog-list", path: "/blog" },
  // Signed out: the home's frame, with no multiplexer and nothing to edit.
  { name: "visitor-home", path: "/", role: "visitor" },
  { name: "visitor-localities", path: "/nj", role: "visitor" },
  { name: "visitor-place", path: "/ocd-jurisdiction/country:us/state:nj/place:e2e_test/government", role: "visitor" },
  {
    name: "visitor-place-activity",
    path: "/ocd-jurisdiction/country:us/state:nj/place:e2e_test/government/activity",
    role: "visitor",
  },
  // Opened into its people, so the outcome chips and warnings are on screen too.
  {
    name: "roster-comparison",
    path: `/roster-comparisons/${ROSTER_COMPARISON_RUN_ID}`,
    role: "maintainer",
    open: async (page) => {
      await page.locator(".rc-jurisdiction").click();
      await page.locator(".rc-jurisdiction-detail .rc-table").waitFor();
    },
  },
  // Interaction states, which no page capture reaches on its own. Forced rather
  // than driven through a real submit — the point is to put the CSS states on
  // screen, and a failing OTP round-trip would make the baseline depend on the
  // error text.
  {
    name: "login-disabled-state",
    path: "/login",
    open: async (page) => {
      await page.locator(".email-login__form input").first().waitFor();
      await page.evaluate(() => {
        for (const el of document.querySelectorAll(
          ".email-login__form input, .email-login__form button",
        )) {
          el.disabled = true;
        }
      });
    },
  },
];

// Pages gated above `contributors` need a matching identity, or they render the
// Unauthorized page and the baseline records nothing about the page itself.
// Regions that legitimately differ between runs. Masked rather than excluded so
// the surrounding layout is still compared.
const VOLATILE = [
  ".streak-graph", // keyed on today's date
  "[data-visual-volatile]",
];

// Wait until nothing has mutated the DOM for `quietMs`.
//
// `networkidle` is not enough. useAuth renders once with every permission false
// and re-renders when /api/permissions resolves, so the nav gains links and the
// whole page reflows — screenshot in that window and the baseline is a coin
// flip. A quiet period is the general form of that wait: it covers permissions,
// late data, and anything else that paints twice, without the spec having to
// know which endpoint each page calls.
async function waitForDomQuiet(page, quietMs = 400, timeoutMs = 15_000) {
  await page.evaluate(
    ([quietMs, timeoutMs]) =>
      new Promise((resolve, reject) => {
        let timer;
        const observer = new MutationObserver(() => {
          clearTimeout(timer);
          timer = setTimeout(finish, quietMs);
        });
        function finish() {
          observer.disconnect();
          clearTimeout(giveUp);
          resolve();
        }
        const giveUp = setTimeout(() => {
          observer.disconnect();
          reject(new Error(`DOM still mutating after ${timeoutMs}ms`));
        }, timeoutMs);
        observer.observe(document.documentElement, {
          subtree: true,
          childList: true,
          attributes: true,
          characterData: true,
        });
        timer = setTimeout(finish, quietMs);
      }),
    [quietMs, timeoutMs],
  );
}

// Font Awesome arrives via a CDN kit *script*, which injects its CSS and only
// then loads the font files. `document.fonts.ready` can resolve before any of
// that starts, so a slow CDN produces a page with every icon missing — which is
// a tens-of-thousands-of-pixels difference, not a subtle one. Wait for the face
// to actually be usable, and fail loudly rather than screenshot a page whose
// icons never arrived.
async function waitForIconFont(page) {
  await page.waitForFunction(
    () =>
      [...document.querySelectorAll(".fa-solid, .fa-regular, .fa-brands")].every(
        (icon) => icon.getClientRects().length === 0,
      ) ||
      [...document.fonts].some(
        (f) => /Font Awesome/i.test(f.family) && f.status === "loaded",
      ),
    undefined,
    { timeout: 20_000 },
  );
}

async function settle(page) {
  // Webfonts change every metric on the page. Without this the first run after a
  // cold cache renders in the fallback face and every baseline is wrong.
  await page.evaluate(() => document.fonts.ready);
  await waitForIconFont(page);
  await page.waitForLoadState("networkidle");
  await waitForDomQuiet(page);
}

// Playwright reads the fixtures a test needs from the literal destructuring in
// its callback, so the roles are spelled out rather than looked up; a visitor has no session.
async function capture(page, { name, path, mode, width, open }) {
  await page.setViewportSize({ width: width.width, height: width.height });
  await page.emulateMedia({ colorScheme: mode });
  await page.goto(path);

  // The inline script in base.html applies the theme before first paint, so
  // this is both the theme gate and the "document is up" gate.
  await expect
    .poll(() => page.evaluate(() => document.documentElement.dataset.theme))
    .toBe(mode);

  await settle(page);
  if (open) {
    await open(page);
    await settle(page);
  }

  await expect(page).toHaveScreenshot(`${name}-${mode}-${width.label}.png`, {
    fullPage: true,
    animations: "disabled",
    caret: "hide",
    mask: VOLATILE.map((selector) => page.locator(selector)),
  });
}

const forRole = (role) =>
  PAGES.filter((p) => (p.role ?? "contributor") === role);

for (const mode of MODES) {
  for (const width of WIDTHS) {
    test.describe(`visual: ${mode} ${width.label}`, () => {
      for (const entry of forRole("contributor")) {
        test(entry.name, async ({ authenticatedPage: page }) => {
          await capture(page, { ...entry, mode, width });
        });
      }

      for (const entry of forRole("maintainer")) {
        test(entry.name, async ({ maintainerPage: page }) => {
          await capture(page, { ...entry, mode, width });
        });
      }

      for (const entry of forRole("admin")) {
        test(entry.name, async ({ adminPage: page }) => {
          await capture(page, { ...entry, mode, width });
        });
      }

      for (const entry of forRole("visitor")) {
        test(entry.name, async ({ page }) => {
          await capture(page, { ...entry, mode, width });
        });
      }
    });
  }
}
