// Mirrors schemas/documents.py: a place's documents, private to maintainers.

import type { LawKind } from "./governing-law.js";

export const ObtainedHow = {
  DOWNLOADED: "downloaded",
  EMAILED: "emailed",
  MAILED: "mailed",
} as const;
export type ObtainedHow = (typeof ObtainedHow)[keyof typeof ObtainedHow];

export const OBTAINED_HOW_LABEL: Record<ObtainedHow, string> = {
  [ObtainedHow.DOWNLOADED]: "downloaded",
  [ObtainedHow.EMAILED]: "emailed",
  [ObtainedHow.MAILED]: "mailed",
};

export const OBTAINED_HOWS = Object.values(ObtainedHow);

// Every LawKind, and what a place sends that is not law.
export type DocumentKind = LawKind | "roster" | "minutes" | "letter";

// What a person says a file is; a field with no value is left out.
export interface DocumentDescription {
  title: string;
  kind: DocumentKind;
  obtained_how: ObtainedHow;
  law_id?: string;
}

// The fields the laws pane reads.
export interface Document {
  id: string;
  jurisdiction_ocdid: string;
  title: string;
  kind: DocumentKind;
  obtained_how: ObtainedHow;
  law_id: string | null;
  created_at: string;
}
