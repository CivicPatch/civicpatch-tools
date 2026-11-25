import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, it, expect } from "vitest";

const FRONTEND_ROOT = fileURLToPath(new URL("../", import.meta.url));
const SKIPPED_DIRS = new Set(["node_modules", "build", "generated", "tests"]);
const SKIPPED_FILES = new Set(["tokens.css"]);
const SOURCE_EXTENSIONS = [".css", ".ts", ".js"];

const listSourceFiles = (dir: string): string[] =>
  readdirSync(dir, { withFileTypes: true }).flatMap(entry => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return SKIPPED_DIRS.has(entry.name) ? [] : listSourceFiles(path);
    if (entry.name.includes(".config.")) return [];
    if (SKIPPED_FILES.has(entry.name)) return [];
    return SOURCE_EXTENSIONS.some(ext => entry.name.endsWith(ext)) ? [path] : [];
  });

const sourceTexts = (): string[] => listSourceFiles(FRONTEND_ROOT).map(path => readFileSync(path, "utf8"));

const countMatches = (texts: string[], pattern: RegExp): number =>
  texts.reduce((total, text) => total + (text.match(pattern)?.length ?? 0), 0);

const countFilesWith = (texts: string[], word: string): number =>
  texts.filter(text => text.includes(word)).length;

const RAW_HEX = /#[0-9a-fA-F]{3,8}\b/g;
const NONZERO_RADIUS = /border-radius:\s*(?!0\b)[^;]+/g;
const OUTER_SHADOW = /box-shadow:\s*(?!inset)[^;]+/g;
const BOLD_WEIGHT = /font-weight:\s*(700|bold)\b/g;
const OUTLINE_REMOVED = /outline:\s*(none|0)\b/g;

// Each count may only go down. A step that lowers one lowers its number here.
const BASELINE = {
  rawHex: 45,
  nonzeroRadius: 143,
  outerShadow: 36,
  boldWeight: 46,
  panelCapFiles: 35,
  pageFocalFiles: 16,
  stripedFiles: 3,
  outlineRemoved: 17,
};

describe("style guards (ratchet: counts may only go down)", () => {
  const texts = sourceTexts();

  it("raw hex colours appear only in tokens.css", () => {
    expect(countMatches(texts, RAW_HEX)).toBeLessThanOrEqual(BASELINE.rawHex);
  });

  it("no non-zero border radius", () => {
    expect(countMatches(texts, NONZERO_RADIUS)).toBeLessThanOrEqual(BASELINE.nonzeroRadius);
  });

  it("no box-shadow other than inset", () => {
    expect(countMatches(texts, OUTER_SHADOW)).toBeLessThanOrEqual(BASELINE.outerShadow);
  });

  it("no bold weights above 600", () => {
    expect(countMatches(texts, BOLD_WEIGHT)).toBeLessThanOrEqual(BASELINE.boldWeight);
  });

  it("no .panel__cap", () => {
    expect(countFilesWith(texts, ".panel__cap")).toBeLessThanOrEqual(BASELINE.panelCapFiles);
  });

  it("no .page-focal", () => {
    expect(countFilesWith(texts, ".page-focal")).toBeLessThanOrEqual(BASELINE.pageFocalFiles);
  });

  it("no .striped", () => {
    expect(countFilesWith(texts, ".striped")).toBeLessThanOrEqual(BASELINE.stripedFiles);
  });

  it("no outline removed (focus stays visible)", () => {
    expect(countMatches(texts, OUTLINE_REMOVED)).toBeLessThanOrEqual(BASELINE.outlineRemoved);
  });
});
