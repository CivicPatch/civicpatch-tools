// Merging two people into one. Pure: no DOM, no state.
//
// Only the policy lives here. The plumbing is `usePeopleState.mergePeople`: the absorbed
// row leaves `currentPeople` and the merge is sent as `same_as`.

import {
  FIELD_SCHEMA,
  getFieldValue,
  isImage,
  isMulti,
  type DiffRecord,
  type FieldSpec,
  type PresentRecord,
} from "../fields/field-model.js";
import { PersonStatus, type PersonCard } from "../people/person-cards.js";

// `keep` — the survivor's value stands. `replace` — the candidate's wins.
// `both` — union for a list, deduped join for an office name.
export const MergeChoice = Object.freeze({
  KEEP: "keep",
  REPLACE: "replace",
  BOTH: "both",
});

export type MergeChoiceKey = (typeof MergeChoice)[keyof typeof MergeChoice];

export interface MergeFieldPlan {
  field: FieldSpec;
  survivorValue: unknown;
  candidateValue: unknown;
  same: boolean;
  choices: MergeChoiceKey[]; // which choices this field allows
  choice: MergeChoiceKey; // the one the merge applies
}

export interface MergePlan {
  survivorId: string;
  absorbedId: string;
  fields: MergeFieldPlan[];
}


// Two fields are never a choice. Aliases are what make a merge durable —
// matching consults them, so the absorbed name resolves to the survivor on the
// next scrape, and a reviewer tidying the list could silently un-merge the pair.
// Sources are documentation, never compared; offering a control over provenance
// only invites fiddling with it.
const ALWAYS_UNION = new Set(["other_names", "source_urls"]);

// A person the reviewer has already decided about is not a candidate: "drop this
// person" and "keep parts of this person" are contradictory answers to the same
// question, so those two states simply do not offer it.
const DECIDED = new Set<string>([PersonStatus.DELETED, PersonStatus.RESTORED]);

export function canMerge(card: PersonCard): boolean {
  return !DECIDED.has(card.status);
}

// Everyone else on the card who is still an open question.
// One per person: somebody in two organizations is two cards but one candidate.
export function mergeCandidates(anchor: PersonCard, cards: PersonCard[]): PersonCard[] {
  const offered: PersonCard[] = [];
  const seen = new Set<string>();
  for (const card of cards) {
    if (card.personId === anchor.personId || !canMerge(card) || seen.has(card.personId)) continue;
    seen.add(card.personId);
    offered.push(card);
  }
  return offered;
}

// ── Survivor ─────────────────────────────────────────────────────────────────

// The record a card is currently editing. A person the scrape didn't find has
// only an old side.
export function liveRecord(card: PersonCard): DiffRecord {
  return card.newRecord ?? card.oldRecord;
}

// First match wins. Scraped ids are ephemeral — resolve_people_ids mints a fresh
// uuid4 for anything it cannot match — so a record already in the database
// always outranks one that is not.
export function chooseSurvivor(a: PersonCard, b: PersonCard): PersonCard {
  const inDatabase = (card: PersonCard) => card.oldRecord != null;
  if (inDatabase(a) !== inDatabase(b)) return inDatabase(a) ? a : b;

  // Both durable (or neither): prefer the one this scrape still matched.
  const matched = (card: PersonCard) => card.newRecord != null;
  if (matched(a) !== matched(b)) return matched(a) ? a : b;

  return a; // caller passes them in frozen order, so `a` is the earlier row
}

// ── Values ───────────────────────────────────────────────────────────────────

function isEmpty(value: unknown): boolean {
  if (value == null) return true;
  if (Array.isArray(value)) return value.length === 0;
  return String(value).trim() === "";
}

function asList(value: unknown): string[] {
  return Array.isArray(value) ? value.filter(Boolean).map(String) : [];
}

function unique(values: string[]): string[] {
  return [...new Set(values)];
}


// A photo is stored as a CDN copy on the old side and a raw scrape URL on the
// new one, so the comparable value is whichever is present.
function readValue(record: DiffRecord, field: FieldSpec): unknown {
  if (isImage(field)) {
    return (record as any)?.cdn_image || (record as any)?.image || "";
  }
  return getFieldValue(record, field.key);
}


function valuesMatch(field: FieldSpec, survivor: unknown, candidate: unknown): boolean {
  if (isMulti(field)) {
    const a = unique(asList(survivor)).sort();
    const b = unique(asList(candidate)).sort();
    return a.length === b.length && a.every((value, i) => value === b[i]);
  }
  return String(survivor ?? "").trim() === String(candidate ?? "").trim();
}

// ── Plan ─────────────────────────────────────────────────────────────────────

function choicesFor(field: FieldSpec): MergeChoiceKey[] {
  if (ALWAYS_UNION.has(field.key)) return [MergeChoice.BOTH];
  if (isMulti(field)) return [MergeChoice.KEEP, MergeChoice.BOTH];
  return [MergeChoice.KEEP, MergeChoice.REPLACE];
}

// Pre-pressed to the link result — the candidate's values win — but only when the
// candidate is a fresh scrape with no database history. Two records that both
// exist are both curated, so neither is the obvious winner and the survivor
// keeps what it has. An empty candidate never displaces a filled survivor.
function defaultChoice(
  field: FieldSpec,
  candidateValue: unknown,
  candidateIsScraped: boolean,
): MergeChoiceKey {
  if (isMulti(field)) return MergeChoice.BOTH;
  if (!candidateIsScraped) return MergeChoice.KEEP;
  return isEmpty(candidateValue) ? MergeChoice.KEEP : MergeChoice.REPLACE;
}

export function planMerge(survivor: PersonCard, candidate: PersonCard): MergePlan {
  const survivorRecord = liveRecord(survivor);
  const candidateRecord = liveRecord(candidate);

  // No old side means the scrape found them and the database has never seen them.
  const candidateIsScraped = candidate.oldRecord == null;

  const fields = FIELD_SCHEMA.map((field) => {
    const survivorValue = readValue(survivorRecord, field);
    const candidateValue = readValue(candidateRecord, field);
    const same = valuesMatch(field, survivorValue, candidateValue);
    return {
      field,
      survivorValue,
      candidateValue,
      same,
      choices: choicesFor(field),
      choice: same
        ? choicesFor(field)[0]
        : defaultChoice(field, candidateValue, candidateIsScraped),
    };
  });

  return {
    survivorId: survivor.personId,
    absorbedId: candidate.personId,
    fields,
  };
}

// ── Apply ────────────────────────────────────────────────────────────────────

function writeValue(record: any, key: string, value: unknown): void {
  if (!key.includes(".")) {
    record[key] = value;
    return;
  }
  const [head, ...rest] = key.split(".");
  record[head] = { ...(record[head] ?? {}) };
  writeValue(record[head], rest.join("."), value);
}

function resolve(entry: MergeFieldPlan): unknown {
  const { field, choice, survivorValue, candidateValue } = entry;
  if (choice === MergeChoice.KEEP) return survivorValue;
  if (choice === MergeChoice.REPLACE) return candidateValue;
  // BOTH is a union. `joinOfficeNames` used to emulate one on the joined office string —
  // splitting on " - ", deduping, re-joining — which labels being a list now does properly.
  return unique([...asList(survivorValue), ...asList(candidateValue)]);
}

// A displaced name is never lost — it becomes an alias, which is what
// `other_names` is for.
function foldAliases(merged: any, survivorName: unknown, candidateName: unknown): void {
  const primary = String(merged.name ?? "").trim();
  const aliases = unique([
    ...asList(merged.other_names),
    String(survivorName ?? "").trim(),
    String(candidateName ?? "").trim(),
  ]);
  merged.other_names = aliases.filter((alias) => alias && alias !== primary);
}

// The reviewer asserting the pair is one human: there are no per-field choices.
export function mergeCards(survivor: PersonCard, candidate: PersonCard): PresentRecord {
  return applyMergePlan(planMerge(survivor, candidate), survivor, candidate);
}

export interface MergePreviewRow {
  field: FieldSpec;
  survivorValue: unknown;
  candidateValue: unknown;
  mergedValue: unknown;
}

// What the confirm shows: each field any of the three records fills.
export function mergePreview(
  survivor: PersonCard,
  candidate: PersonCard,
  merged: PresentRecord,
): MergePreviewRow[] {
  return FIELD_SCHEMA.map((field) => ({
    field,
    survivorValue: readValue(liveRecord(survivor), field),
    candidateValue: readValue(liveRecord(candidate), field),
    mergedValue: readValue(merged as DiffRecord, field),
  })).filter((row) => ![row.survivorValue, row.candidateValue, row.mergedValue].every(isEmpty));
}

// The merged value's items the survivor did not have: what the confirm marks "+".
export function cameFromCandidate(row: MergePreviewRow): string[] {
  if (isMulti(row.field)) {
    const had = new Set(asList(row.survivorValue));
    return asList(row.mergedValue).filter((value) => !had.has(value));
  }
  const merged = String(row.mergedValue ?? "").trim();
  return merged && merged !== String(row.survivorValue ?? "").trim() ? [merged] : [];
}

// The merged person: the survivor's id, the plan's values. The absorbed record is
// dropped by the caller — publish reads its absence as a deletion.
export function applyMergePlan(
  plan: MergePlan,
  survivor: PersonCard,
  candidate: PersonCard,
): PresentRecord {
  const survivorRecord = (liveRecord(survivor) ?? {}) as any;
  const candidateRecord = (liveRecord(candidate) ?? {}) as any;
  const merged: any = { ...survivorRecord, id: plan.survivorId };

  for (const entry of plan.fields) {
    if (isImage(entry.field)) {
      // The old side's value is a CDN copy of a URL the scrape no longer serves,
      // so a replaced photo is written raw and the stale copy dropped.
      const value = resolve(entry);
      if (entry.choice === MergeChoice.REPLACE) {
        merged.image = value;
        merged.cdn_image = null;
      }
      continue;
    }
    writeValue(merged, entry.field.key, resolve(entry));
  }

  foldAliases(merged, survivorRecord.name, candidateRecord.name);

  // Everything outside FIELD_SCHEMA comes from the survivor by the spread above.
  // That is right for jurisdiction_ocdid, which cannot differ — the card is
  // scoped to one jurisdiction — but wrong for a timestamp, where the merged
  // record should not look older than the data it just absorbed.
  const timestamps = [survivorRecord.updated_at, candidateRecord.updated_at].filter(Boolean);
  if (timestamps.length) merged.updated_at = timestamps.sort().at(-1);

  // A seat exists only on the published side. `liveRecord` prefers `newRecord`, which for
  // someone the scrape found is derived and carries no membership — so the spread above drops
  // it, and the merged person reads as never having answered the post question.
  //
  // The candidate is the fallback, not just the survivor: `chooseSurvivor` picks by database
  // presence and scrape match, neither of which guarantees the one actually holding the seat
  // wins — two published duplicates where only the absorbed one is currently seated would
  // otherwise merge into someone with no office at all.
  const seat =
    (survivor.oldRecord as any)?.memberships ?? (candidate.oldRecord as any)?.memberships;
  if (seat) merged.memberships = seat;

  return merged as PresentRecord;
}
