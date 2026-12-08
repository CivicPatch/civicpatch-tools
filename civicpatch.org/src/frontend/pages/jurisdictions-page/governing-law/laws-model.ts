// The laws list as the page keeps it: each write's answer folded in, no refetch.

import { urlError } from "../../../components/fields/field-validation.js";
import type { SavedLaw } from "../../../schemas/governing-law.js";

export const withAdded = (laws: SavedLaw[], added: SavedLaw): SavedLaw[] => [...laws, added];

export const withChanged = (laws: SavedLaw[], changed: SavedLaw): SavedLaw[] =>
  laws.map((law) => (law.id === changed.id ? changed : law));

export const without = (laws: SavedLaw[], lawId: string): SavedLaw[] => laws.filter((law) => law.id !== lawId);

export const sourceOf = (law: SavedLaw): string => (law.listed_by ? `listed by ${law.listed_by}` : "added by hand");

// A blank url is a law a list names without a link, which the API takes as null.
export const urlOrNull = (value: string): string | null => (value.trim() ? value.trim() : null);

// A blank link is fine; anything else must be a web address, the only kind the list links.
export const linkError = (value: string): string | null => {
  const url = urlOrNull(value);
  return url === null ? null : urlError(url);
};

// Only a web address becomes a link: a stored url came from a list or a person, not from this form.
export const isWebLink = (url: string | null): url is string => url !== null && urlError(url) === null;
