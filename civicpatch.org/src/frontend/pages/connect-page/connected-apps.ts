import { html, nothing } from "lit-html";
import { useState, useEffect } from "haunted";
import { fetchConnectedApps, disconnectApp } from "../../api.js";
import { formatDate } from "./api-key-tables.js";

// Mirrors ConnectedApp in schemas/connected_apps.py.
type ConnectedApp = {
  client_id: string;
  name: string;
  granted_at: string;
};

export type ConnectedAppsState = {
  apps: ConnectedApp[];
  disconnectingId: string | null;
  error: string | null;
  disconnect: (clientId: string) => Promise<void>;
};

/** The apps signed in as this user over OAuth. `enabled` false loads nothing. */
export function useConnectedApps(enabled: boolean): ConnectedAppsState {
  const [apps, setApps] = useState<ConnectedApp[]>([]);
  const [disconnectingId, setDisconnectingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const { data } = await fetchConnectedApps();
      setApps(data);
    } catch (e) {
      setError(String(e));
    }
  };

  useEffect(() => {
    if (enabled) load();
  }, [enabled]);

  const disconnect = async (clientId: string) => {
    setDisconnectingId(clientId);
    try {
      await disconnectApp(clientId);
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setDisconnectingId(null);
    }
  };

  return { apps, disconnectingId, error, disconnect };
}

function renderApps(state: ConnectedAppsState) {
  if (!state.apps.length) return html`<p class="connect-hint">No apps connected.</p>`;
  return html`
    <div class="api-keys__scroll">
      <table class="api-keys__table">
        <thead>
          <tr>
            <th>app</th>
            <th>connected</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          ${state.apps.map(
            (app) => html`
              <tr>
                <td>${app.name}</td>
                <td>${formatDate(app.granted_at)}</td>
                <td class="api-key__actions">
                  <button
                    type="button"
                    class="civ-action-btn"
                    ?disabled=${state.disconnectingId === app.client_id}
                    @click=${() => state.disconnect(app.client_id)}
                  >
                    Disconnect
                  </button>
                </td>
              </tr>
            `,
          )}
        </tbody>
      </table>
    </div>
    <p class="connect-hint">A disconnected app stops within the hour.</p>
  `;
}

export function renderConnectedApps(state: ConnectedAppsState) {
  return html`
    <div class="pane__title"><b>connected apps</b><span>${state.apps.length}</span></div>
    ${state.error ? html`<p class="connect-error">${state.error}</p>` : nothing}
    ${renderApps(state)}
  `;
}
