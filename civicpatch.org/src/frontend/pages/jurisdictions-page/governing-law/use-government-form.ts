// Contract: one save of the government form at a time, its failure shown on the form row.

import { useState } from "haunted";

export interface GovernmentFormState {
  saving: boolean;
  error: string | null;
  onChange: (value: string) => void;
}

export function useGovernmentForm(save: (value: string) => Promise<void>): GovernmentFormState {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const onChange = async (value: string) => {
    setSaving(true);
    setError(null);
    try {
      await save(value);
    } catch (e: any) {
      setError(e.message ?? "Failed to save the government form.");
    } finally {
      setSaving(false);
    }
  };
  return { saving, error, onChange };
}
