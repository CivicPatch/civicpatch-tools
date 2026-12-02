import { useEffect, useState } from "haunted";
import { fetchLocalStatus } from "../../api.js";

// Keyed on the selected state, and reset when it clears.
export function useStateCoverage(selectedState: string) {
  const [localStatus, setLocalStatus] = useState<Record<string, unknown>>({});

  useEffect(() => {
    if (!selectedState) {
      setLocalStatus({});
      return;
    }
    fetchLocalStatus(selectedState)
      .then((d: any) => setLocalStatus(d.data ?? {}))
      .catch(() => {});
  }, [selectedState]);

  return { localStatus };
}
