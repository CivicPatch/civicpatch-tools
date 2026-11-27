/**
 * WCAG 2.x AA contrast and the other axe rules tagged wcag2aa, on each page in
 * each of the four palettes. axe-core is injected from node_modules, so this
 * checks the rendered DOM, not a stub.
 */

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test, expect } from "../fixtures/index.js";
import { SCALE_CHANGESET_ID } from "../fixtures/db.js";
import { PALETTE_IDS, paletteEntry } from "../fixtures/palettes.js";

const AXE_SOURCE = readFileSync(join(__dirname, "../node_modules/axe-core/axe.min.js"), "utf8");
const AXE_TAGS = ["wcag2a", "wcag2aa", "wcag21aa"];

const PAGES = [
  { name: "home", path: "/" },
  { name: "login", path: "/login" },
  { name: "review-landing", path: "/review?state=nj" },
  { name: "review-session", path: `/review/session?changeset_id=${SCALE_CHANGESET_ID}` },
  { name: "settings", path: "/settings" },
];


for (const palette of PALETTE_IDS) {
  test.describe(`contrast: ${palette}`, () => {
    for (const entry of PAGES) {
      test(entry.name, async ({ authenticatedPage: page }) => {
        await page.addInitScript(
          ([key, value]) => localStorage.setItem(key, value),
          ["app:theme", paletteEntry(palette)],
        );
        await page.goto(entry.path);
        await page.addScriptTag({ content: AXE_SOURCE });
        const results = await page.evaluate((tags) => window.axe.run(document, { runOnly: { type: "tag", values: tags } }), AXE_TAGS);
        const failures = results.violations.map((v) => `${v.id}: ${v.nodes.length} node(s) ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
        expect(failures).toEqual([]);
      });
    }
  });
}
