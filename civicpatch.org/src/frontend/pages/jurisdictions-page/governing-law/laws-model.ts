// The laws list as the page keeps it: each write's answer folded in, no refetch.

import { urlError } from "../../../components/fields/field-validation.js";
import type { SavedLaw } from "../../../schemas/governing-law.js";

// A save of a kind the place has answers that law's own row, so it takes its place; any other is new.
export const withSaved = (laws: SavedLaw[], saved: SavedLaw): SavedLaw[] =>
  laws.some((law) => law.id === saved.id) ? laws.map((law) => (law.id === saved.id ? saved : law)) : [...laws, saved];

export const without = (laws: SavedLaw[], lawId: string): SavedLaw[] => laws.filter((law) => law.id !== lawId);

// A law's link must be a web address, the only kind the list links.
export const linkError = (value: string): string | null => urlError(value.trim());

// Only a web address becomes a link: the database itself doesn't check a stored url.
export const isWebLink = (url: string): boolean => urlError(url) === null;
