import { useState, useEffect } from "haunted";
import { fetchApiKeys, createApiKey, revokeApiKey } from "../../api.js";
import { AGENT_SCOPE, type ApiKey, type ApiKeyScope } from "./api-key-tables.js";

export type CreatedKey = {
  api_key: string;
  scope: ApiKeyScope;
};

export type ApiKeysState = {
  keys: ApiKey[];
  created: CreatedKey | null;
  label: string;
  scope: ApiKeyScope;
  creating: boolean;
  revokingId: number | null;
  error: string | null;
  setLabel: (label: string) => void;
  setScope: (scope: ApiKeyScope) => void;
  create: (e: Event) => Promise<void>;
  revoke: (id: number) => Promise<void>;
  dismissCreated: () => void;
};

/** The signed-in maintainer's keys, and the one just made. `enabled` false loads nothing. */
export function useApiKeys(enabled: boolean): ApiKeysState {
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [created, setCreated] = useState<CreatedKey | null>(null);
  const [label, setLabel] = useState("");
  const [scope, setScope] = useState<ApiKeyScope>(AGENT_SCOPE);
  const [creating, setCreating] = useState(false);
  const [revokingId, setRevokingId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const { data } = await fetchApiKeys();
      setKeys(data);
    } catch (e) {
      setError(String(e));
    }
  };

  useEffect(() => {
    if (enabled) load();
  }, [enabled]);

  const create = async (e: Event) => {
    e.preventDefault();
    setCreating(true);
    setError(null);
    try {
      const body = await createApiKey({ label, scope });
      // Shown once and never again: it is stored hashed, so there is nothing to show later.
      setCreated({ api_key: body.api_key, scope });
      setLabel("");
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setCreating(false);
    }
  };

  const revoke = async (id: number) => {
    setRevokingId(id);
    try {
      await revokeApiKey(id);
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setRevokingId(null);
    }
  };

  return {
    keys,
    created,
    label,
    scope,
    creating,
    revokingId,
    error,
    setLabel,
    setScope,
    create,
    revoke,
    dismissCreated: () => setCreated(null),
  };
}
