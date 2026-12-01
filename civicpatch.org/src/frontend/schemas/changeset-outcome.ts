// Mirrors ChangesetOutcome in civicpatch.org/src/schemas/changeset_summaries.py.
export const ChangesetOutcome = {
  PUBLISHED: "published",
  TO_REVIEW: "to_review",
  DISMISSED: "dismissed",
} as const;

export type ChangesetOutcome = (typeof ChangesetOutcome)[keyof typeof ChangesetOutcome];

export const CHANGESET_OUTCOMES: ChangesetOutcome[] = [
  ChangesetOutcome.PUBLISHED,
  ChangesetOutcome.TO_REVIEW,
  ChangesetOutcome.DISMISSED,
];

export const CHANGESET_OUTCOME_LABELS: Record<ChangesetOutcome, string> = {
  [ChangesetOutcome.PUBLISHED]: "published",
  [ChangesetOutcome.TO_REVIEW]: "to review",
  [ChangesetOutcome.DISMISSED]: "dismissed",
};
