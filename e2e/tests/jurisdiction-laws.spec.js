/**
 * User story: a maintainer keeps a place's laws on its page, one row per kind, under its state's
 *
 * Given I am a maintainer on the test jurisdiction
 * When I add a charter link from the charter row's popup, then edit it to a new link
 * Then the row shows each link in turn, still one charter row, and the feed has an edit line for each
 * When I type a link in its popup and close it without saving, the popup shows the saved link again
 * When I remove the charter from its popup
 * Then the row has no link and offers to add one
 * And the state's statute shows under the state, linking to the state's page, with no edit
 * When I send the code's text from its popup, then remove it
 * Then the upload carries the law's id, kind and how I got it, the row says the text was uploaded,
 * and after removing it the row no longer does
 * When I follow the code's kind label, then the next part in its rail
 * Then the code opens on its first part, and the second part's page opens
 * Given I am signed in without maintainer rights
 * Then I see the state's and the place's laws, each linking its source, with no edit or add and no link to a
 * law's page
 *
 * Law saves and the first test's documents list are real: the law routes, the documents GET and the e2e
 * database. The second test stubs the documents routes (`page.route`), so a change to the upload's or removal's
 * shape on the server is not caught here; the documents unit and integration tests cover the server side.
 */

import { test, expect } from "../fixtures/index.js";
import {
  TEST_JURISDICTION_OCDID,
  TEST_LAW_ID,
  TEST_LAW_URL,
  TEST_FIRST_PART_ID,
  TEST_SECOND_PART_ID,
  TEST_STATE_LAW_URL,
} from "../fixtures/db.js";

const CHARTER_URL = "https://e2e-laws.example.gov/charter";
const NEW_CHARTER_URL = "https://e2e-laws.example.gov/charter-2024";
const DOCUMENTS = `**/api/v1/jurisdictions/${TEST_JURISDICTION_OCDID}/documents`;

const rowOf = (laws, kind) => laws.locator(".governing-law__row", { has: laws.page().getByText(kind, { exact: true }) });

async function saveLink(page, laws, trigger, url) {
  await laws.getByRole("button", { name: trigger }).click();
  const link = page.getByLabel("Link to the Charter's table of contents");
  await link.fill(url);
  await page.locator(".law-edit:popover-open").getByRole("button", { name: "Save" }).click();
}

test("a maintainer adds, replaces and removes a kind's link, and sees the state's law read-only", async ({
  maintainerPage: page,
}) => {
  const startedAt = new Date().toISOString();
  await page.goto(`/${TEST_JURISDICTION_OCDID}`);
  const laws = page.locator("#laws");

  // Add on a fresh seed, Edit on a retry that finds the first run's charter.
  await saveLink(page, laws, /^(Add|Edit) Charter$/, CHARTER_URL);
  await expect(rowOf(laws, "Charter").locator(`a[href="${CHARTER_URL}"]`)).toHaveCount(1);

  await saveLink(page, laws, "Edit Charter", NEW_CHARTER_URL);
  await expect(rowOf(laws, "Charter").locator(`a[href="${NEW_CHARTER_URL}"]`)).toHaveCount(1);
  await expect(laws.locator(`a[href="${CHARTER_URL}"]`)).toHaveCount(0);
  await expect(rowOf(laws, "Charter")).toHaveCount(1);

  const statute = rowOf(laws, "Statute");
  await expect(statute.locator(`a[href="${TEST_STATE_LAW_URL}"]`)).toHaveCount(1);
  await expect(statute.getByRole("button")).toHaveCount(0);
  await expect(laws.getByRole("link", { name: "New Jersey" })).toHaveAttribute("href", "/nj");

  // A lone row's feed line carries no field values, so this counts lines rather than reading them.
  const lines = await linesSince(page, startedAt);
  expect(lines.map((line) => line.kind)).toEqual(["edits", "edits"]);

  await laws.getByRole("button", { name: "Edit Charter" }).click();
  const link = page.getByLabel("Link to the Charter's table of contents");
  await link.fill("https://e2e-laws.example.gov/abandoned");
  await page.keyboard.press("Escape");
  await laws.getByRole("button", { name: "Edit Charter" }).click();
  await expect(link).toHaveValue(NEW_CHARTER_URL);
  await page.locator(".law-edit:popover-open").getByRole("button", { name: "Remove the Charter" }).click();
  await expect(laws.locator(`a[href="${NEW_CHARTER_URL}"]`)).toHaveCount(0);
  await expect(laws.getByRole("button", { name: "Add Charter" })).toHaveCount(1);
});

test("a maintainer sends a law's text and removes it", async ({ maintainerPage: page }) => {
  const sent = [];
  let documents = [];
  await page.route(DOCUMENTS, async (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: { data: documents } });
    sent.push(route.request().postData() ?? "");
    const document = {
      id: "e2e-document-1",
      jurisdiction_ocdid: TEST_JURISDICTION_OCDID,
      title: "E2E Municipal Code",
      kind: "code",
      obtained_how: "emailed",
      law_id: TEST_LAW_ID,
      created_at: new Date().toISOString(),
    };
    documents = [document];
    return route.fulfill({ json: { data: { document, pipeline_run_id: null } } });
  });
  await page.route(`${DOCUMENTS}/e2e-document-1`, (route) => {
    documents = [];
    return route.fulfill({ json: { data: null } });
  });
  await page.goto(`/${TEST_JURISDICTION_OCDID}`);
  const laws = page.locator("#laws");
  const code = rowOf(laws, "Code library");

  await laws.getByRole("button", { name: "Edit Code library" }).click();
  const editor = page.locator(".law-edit:popover-open");
  await editor.getByLabel("The law's text").setInputFiles({ name: "code.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4") });
  await editor.getByLabel("How you got it").selectOption("emailed");
  await editor.getByRole("button", { name: "Save" }).click();

  await expect(code).toContainText("text uploaded");
  expect(sent).toHaveLength(1);
  expect(sent[0]).toContain(`"law_id":"${TEST_LAW_ID}"`);
  expect(sent[0]).toContain('"kind":"code"');
  expect(sent[0]).toContain('"obtained_how":"emailed"');

  await laws.getByRole("button", { name: "Edit Code library" }).click();
  await page.getByRole("button", { name: "Remove the Code library's text" }).click();
  await expect(code).not.toContainText("text uploaded");
});

test("a maintainer opens the code from the laws pane on its first part and moves to the next by links alone", async ({
  maintainerPage: page,
}) => {
  await page.goto(`/${TEST_JURISDICTION_OCDID}`);
  const laws = page.locator("#laws");
  await expect(laws.getByRole("link", { name: "E2E Municipal Code" })).toHaveAttribute("href", TEST_LAW_URL);

  await laws.getByRole("link", { name: "Code library", exact: true }).click();

  await expect(page).toHaveURL(`/laws/${TEST_LAW_ID}/parts/${TEST_FIRST_PART_ID}`);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("E2E Chapter 1");

  await page.getByRole("navigation", { name: "Contents of E2E Municipal Code" }).getByRole("link", { name: "E2E Chapter 2" }).click();

  await expect(page).toHaveURL(`/laws/${TEST_LAW_ID}/parts/${TEST_SECOND_PART_ID}`);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("E2E Chapter 2");
});

async function linesSince(page, since) {
  const response = await page.request.get("/api/v1/activities?per_page=100");
  const body = await response.json();
  return body.data.filter((line) => line.jurisdiction_ocdid === TEST_JURISDICTION_OCDID && line.started_at >= since);
}

test("a signed-in user without maintainer rights reads the laws without controls", async ({
  authenticatedPage: page,
}) => {
  await page.goto(`/${TEST_JURISDICTION_OCDID}`);
  const laws = page.locator("#laws");

  const code = laws.locator(".governing-law__row", { has: page.locator(`a[href="${TEST_LAW_URL}"]`) });
  await expect(code).toContainText("Code library");
  await expect(code).toContainText("E2E Municipal Code");
  await expect(laws.locator(`a[href="${TEST_STATE_LAW_URL}"]`)).toHaveCount(1);
  await expect(laws.getByRole("button", { name: /^(Edit|Add) / })).toHaveCount(0);
  await expect(laws.locator("form")).toHaveCount(0);
  await expect(laws.locator('a[href^="/laws/"]')).toHaveCount(0);
  await expect(laws.getByRole("link", { name: "E2E Municipal Code" })).toHaveAttribute("href", TEST_LAW_URL);
});
