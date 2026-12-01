// Seeded once per run (global-setup.js), signed in once per worker; never signed out per test,
// since the test users are shared and that would sign out every worker. Tokens expire on their own.
import { test as base } from "@playwright/test";
import { createTestSession, injectSessionCookies } from "../fixtures/auth.js";
import { ADMIN_USER, MAINTAINER_USER, TEST_USER, presetDefaultState } from "../fixtures/index.js";

export { expect } from "@playwright/test";

const BASE_URL = process.env.BASE_URL ?? "http://localhost:8001";

const signIn = (user) =>
  createTestSession(user.provider, user.provider_user_id, user.email, user.role);

async function signedInPage(page, context, session) {
  await injectSessionCookies(context, session.token, session.csrfNonce, BASE_URL);
  await presetDefaultState(page);
  return page;
}

export const test = base.extend({
  sessions: [
    async ({}, use) => {
      await use({
        contributor: await signIn(TEST_USER),
        maintainer: await signIn(MAINTAINER_USER),
        admin: await signIn(ADMIN_USER),
      });
    },
    { scope: "worker" },
  ],
  authenticatedPage: async ({ page, context, sessions }, use) => {
    await use(await signedInPage(page, context, sessions.contributor));
  },
  maintainerPage: async ({ page, context, sessions }, use) => {
    await use(await signedInPage(page, context, sessions.maintainer));
  },
  adminPage: async ({ page, context, sessions }, use) => {
    await use(await signedInPage(page, context, sessions.admin));
  },
});
