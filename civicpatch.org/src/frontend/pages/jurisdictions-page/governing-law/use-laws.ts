// The laws pane's state: the page's own `laws`, each write's answer folded in, one write at a time.

import { useState } from "haunted";
import { removeLaw, saveLaw } from "../../../api.js";
import type { Law, SavedLaw } from "../../../schemas/governing-law.js";
import type { LawsHandlers } from "./laws.js";
import { withSaved, without } from "./laws-model.js";

export interface LawsState {
  laws: SavedLaw[];
  writing: boolean;
  error: string | null;
  handlers: LawsHandlers;
}

export function useLaws(jurisdictionOcdid: string, initial: SavedLaw[]): LawsState {
  const [laws, setLaws] = useState<SavedLaw[]>(initial);
  const [error, setError] = useState<string | null>(null);
  const [writing, setWriting] = useState(false);

  // The pane's controls are disabled until a write settles.
  const runWrite = async (write: () => Promise<void>): Promise<boolean> => {
    setError(null);
    setWriting(true);
    try {
      await write();
      return true;
    } catch (err: any) {
      setError(err.message);
      return false;
    } finally {
      setWriting(false);
    }
  };

  const handlers: LawsHandlers = {
    onSave: (law: Law) =>
      runWrite(async () => {
        const saved = await saveLaw(jurisdictionOcdid, law);
        setLaws((current: SavedLaw[]) => withSaved(current, saved));
      }),
    onRemove: (law: SavedLaw) =>
      runWrite(async () => {
        await removeLaw(jurisdictionOcdid, law.id);
        setLaws((current: SavedLaw[]) => without(current, law.id));
      }),
  };

  return { laws, writing, error, handlers };
}
