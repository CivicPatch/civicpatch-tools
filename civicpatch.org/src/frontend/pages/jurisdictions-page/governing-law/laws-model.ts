// The laws pane's decisions: one slot per kind a place keeps, each row's status line, an upload's description.

import { urlError } from "../../../components/fields/field-validation.js";
import { LAW_KIND_LABEL, TRIED_REASON_LABEL, type Law, type LawKind, type LawRead, type SavedLaw } from "../../../schemas/governing-law.js";
import { OBTAINED_HOW_LABEL, type Document, type DocumentDescription, type ObtainedHow } from "../../../schemas/documents.js";
import { formatDay, utcDay } from "../../../utils/day-format.js";
import { siteOf } from "./governing-law-model.js";

// A place's own kinds; the constitution and statutes are its state's.
export const PLACE_LAW_KINDS: LawKind[] = ["charter", "code", "optional_plan", "ballot_measure"];
export const STATE_LAW_KINDS: LawKind[] = ["constitution", "statute"];

const STATE_OCDID = /^ocd-jurisdiction\/country:us\/state:[a-z]{2}\/government$/;

export const lawKindsFor = (jurisdictionOcdid: string): LawKind[] =>
  STATE_OCDID.test(jurisdictionOcdid) ? STATE_LAW_KINDS : PLACE_LAW_KINDS;

export interface LawSlot {
  kind: LawKind;
  law: SavedLaw | null;
}

export interface LawStatus {
  text: string;
  // A failure: the review tally's "missing" red.
  short: boolean;
}

// A saved law of a kind the level has no slot for still gets its row, so nothing saved is hidden.
export function lawSlots(laws: SavedLaw[], kinds: LawKind[]): LawSlot[] {
  const slotKinds = [...kinds];
  for (const law of laws) {
    if (!slotKinds.includes(law.kind)) slotKinds.push(law.kind);
  }
  return slotKinds.map((kind) => ({ kind, law: laws.find((law) => law.kind === kind) ?? null }));
}

// A save of a kind the place has answers that law's own row, so it takes its place; any other is new.
export const withSaved = (laws: SavedLaw[], saved: SavedLaw): SavedLaw[] =>
  laws.some((law) => law.id === saved.id) ? laws.map((law) => (law.id === saved.id ? saved : law)) : [...laws, saved];

export const without = (laws: SavedLaw[], lawId: string): SavedLaw[] => laws.filter((law) => law.id !== lawId);

// The server writes every field of a law, so a new link carries the saved law's name, citation and source.
export function linkChange(kind: LawKind, law: SavedLaw | null, url: string): Law {
  if (!law) return { kind, url };
  return { kind, url, name: law.name ?? undefined, citation: law.citation ?? undefined, source_url: law.source_url ?? undefined };
}

// A law's link must be a web address, the only kind the list links.
export const linkError = (value: string): string | null => urlError(value.trim());

// Only a web address becomes a link: the database itself doesn't check a stored url.
export const isWebLink = (url: string): boolean => urlError(url) === null;

export const lawTitle = (law: SavedLaw): string => law.name ?? siteOf(law.url);

// Contract: the route core.law_pages.law_href builds.
export const lawPageUrl = (lawId: string): string => `/laws/${lawId}`;

const day = (moment: string): string => formatDay(utcDay(new Date(moment)));

const runs = (count: number): string => (count === 1 ? "1 run" : `${count} runs`);

const partCount = (count: number): string => (count === 1 ? "1 part" : `${count} parts`);

// Documents come newest first, so the first linked to the law is the text a run reads.
export const textOf = (documents: Document[], lawId: string): Document | null =>
  documents.find((document) => document.law_id === lawId) ?? null;

export const textLine = (text: Document): string =>
  `${text.title}, ${day(text.created_at)}, ${OBTAINED_HOW_LABEL[text.obtained_how]}`;

export function lawStatus(read: LawRead | null, text: Document | null): LawStatus {
  if (text) return { text: `text uploaded ${day(text.created_at)}`, short: false };
  if (!read) return { text: "not read yet", short: false };
  if (read.failure) {
    const streak = read.failing_runs ? `, ${runs(read.failing_runs)}` : "";
    return { text: `${TRIED_REASON_LABEL[read.failure]}${streak}`, short: true };
  }
  if (!read.last_read_at) return { text: "not read yet", short: false };
  const parts = read.parts ? `, ${partCount(read.parts)}` : "";
  return { text: `read ${day(read.last_read_at)}${parts}`, short: false };
}

export const textDescription = (law: SavedLaw, obtainedHow: ObtainedHow): DocumentDescription => ({
  title: law.name ?? LAW_KIND_LABEL[law.kind],
  kind: law.kind,
  obtained_how: obtainedHow,
  law_id: law.id,
});
