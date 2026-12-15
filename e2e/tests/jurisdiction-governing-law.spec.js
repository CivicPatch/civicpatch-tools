/**
 * User story: a maintainer reads what a place's law says its government is, and sets its form there.
 *
 * Given I am a maintainer on a place whose law pipeline 2 has read, with no form saved
 * When I pick a form from the Form row's edit in the governing law pane
 * Then the row names the form, and the jurisdiction details pane no longer offers to edit it
 * When I open a post's quotes
 * Then a popup lists each quote with a link to its source
 *
 * The form save is real: the government form route, its organizations and the e2e database.
 */

import { test, expect } from "../fixtures/index.js";
import { FORM_JURISDICTION_OCDID, FORM_POST_LABEL, FORM_QUOTE, FORM_QUOTE_URL } from "../fixtures/db.js";

test("a maintainer sets the form from the governing law pane and reads a post's quotes", async ({
  maintainerPage: page,
}) => {
  await page.goto(`/${FORM_JURISDICTION_OCDID}`);
  const pane = page.locator("#governing-law");
  const formRow = pane.locator(".governing-law__row", { has: page.getByText("Form", { exact: true }) });
  await expect(formRow).toContainText("none");

  await pane.getByRole("button", { name: "Edit the government form" }).click();
  await page.getByRole("combobox", { name: "Government form" }).selectOption("mayor_council");
  await expect(formRow).toContainText("Mayor council");
  await expect(page.locator("civ-jurisdiction-details")).not.toContainText("Government form");

  await pane.getByRole("button", { name: `Quotes for ${FORM_POST_LABEL}` }).click();
  const quotes = page.locator(".governing-law__quotes:popover-open");
  await expect(quotes.getByRole("listitem")).toHaveCount(2);
  await expect(quotes).toContainText(FORM_QUOTE);
  await expect(quotes.locator(`a[href="${FORM_QUOTE_URL}"]`).first()).toBeVisible();
});
