/**
 * User story: an app asks to connect, and someone who may not approve it is told why
 *
 * Given I am signed in below maintainer
 * When an app sends me to the consent page
 * Then the page says only maintainers can connect an app, in the narrow consent block
 *
 * The approve and deny form needs a live Supabase authorization request, which the e2e stack
 * cannot mint, so only the message state is covered here.
 */

import { test, expect } from "../fixtures/index.js";

test("someone below maintainer is told only maintainers can connect an app", async ({
  authenticatedPage: page,
}) => {
  await page.goto("/oauth/consent?authorization_id=e2e-request");

  const consent = page.locator(".consent");
  await expect(consent.getByRole("heading", { name: "Connect an app" })).toBeVisible();
  await expect(consent.locator(".consent__lede")).toHaveText(
    "Only maintainers can connect an app to civicpatch.",
  );
  expect((await consent.boundingBox()).width).toBeLessThanOrEqual(460);
});
