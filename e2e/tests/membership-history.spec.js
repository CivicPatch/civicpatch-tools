/**
 * User story: a visitor reads a roster as it stood on a past day, and one person's history
 *
 * Given a post Olive held from 10 jan 2024 until Ian replaced her on 7 jan 2025
 * When I open the jurisdiction as of 1 jun 2024
 * Then the title names the day, Olive is listed and Ian is not, and "changed since" counts the handover
 * When I go back to today
 * Then the date leaves the URL and Ian is listed
 * When I open Olive's page from the past roster
 * Then it names her, her organization and the day she was last listed
 * And a maintainer on a past day is told past dates are read-only
 *
 * Seeded, not stubbed: the history comes from the e2e database through the real endpoints.
 */

import { test, expect } from "../fixtures/index.js";
import {
  HISTORY_COUNCIL,
  HISTORY_INCOMING,
  HISTORY_JURISDICTION_OCDID,
  HISTORY_OUTGOING,
  personUuid,
} from "../fixtures/db.js";

const PAST_ROSTER = `/${HISTORY_JURISDICTION_OCDID}?as_of=2024-06-01`;

test("a past day shows who was listed then, and today is one link away", async ({ page, dbFixtures }) => {
  await page.goto(PAST_ROSTER);

  await expect(page.locator(".jurisdiction-page__h1")).toContainText("on 1 jun 2024");
  const roster = page.locator(".roster-pane");
  await expect(roster.getByRole("link", { name: HISTORY_OUTGOING.name })).toBeVisible();
  await expect(roster).not.toContainText(HISTORY_INCOMING.name);
  await expect(page.locator(".roster-changes__summary")).toContainText("1 added, 1 no longer listed");

  await page.getByRole("link", { name: "back to today" }).click();
  await expect(page).not.toHaveURL(/as_of=/);
  await expect(roster.getByRole("link", { name: HISTORY_INCOMING.name })).toBeVisible();
});

test("a name on the past roster opens that person's history", async ({ page, dbFixtures }) => {
  await page.goto(PAST_ROSTER);
  await page.locator(".roster-pane").getByRole("link", { name: HISTORY_OUTGOING.name }).click();

  await expect(page).toHaveURL(`/people/${personUuid(HISTORY_OUTGOING.id)}`);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(HISTORY_OUTGOING.name);
  await expect(page.getByRole("heading", { level: 2, name: HISTORY_COUNCIL })).toBeVisible();
  await expect(page.locator(".person-membership")).toContainText("7 jan 2025");
});

test("a maintainer on a past day is told it is read-only", async ({ maintainerPage: page }) => {
  await page.goto(PAST_ROSTER);

  await expect(page.getByText("past dates are read-only")).toBeVisible();
});
