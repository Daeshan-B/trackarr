import { useCallback, useEffect, useState } from "react";
import { api, type ProwlarrConfig } from "../api";
import { errorMessage } from "../messages";
import { formatDateTime } from "../format";
import { Alert, Panel } from "./ui";

/** The connection to Prowlarr. */
export default function ProwlarrPanel({ onSynced }: { onSynced?: () => void }) {
  const [config, setConfig] = useState<ProwlarrConfig | null>(null);
  const [url, setUrl] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [enabled, setEnabled] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const cfg = await api.prowlarr();
      setConfig(cfg);
      setUrl(cfg.url);
      setEnabled(cfg.enabled);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function run(action: "save" | "test" | "sync") {
    setBusy(action);
    setError(null);
    setMessage(null);
    try {
      if (action === "save") {
        const cfg = await api.updateProwlarr({
          url: url.trim(),
          api_key: apiKey || null,
          enabled,
        });
        setConfig(cfg);
        setApiKey("");
        setMessage(cfg.enabled && !cfg.last_error ? "Saved and synced." : "Saved.");
      } else if (action === "test") {
        const result = await api.testProwlarr();
        setMessage(
          `Prowlarr reachable — ${result.enabled} of ${result.indexers} indexers enabled.`,
        );
      } else {
        const result = await api.syncProwlarr();
        // A failed sync is shown from the reloaded settings below.
        if (result.errors.length === 0)
          setMessage(
            `Synced: ${result.added} added, ${result.updated} updated, ${result.removed} removed.`,
          );
      }
      await load();
      onSynced?.();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  return (
    <Panel title="Prowlarr">
      <div className="form-grid">
        <label className="field field-wide">
          <span className="field-label">Prowlarr URL</span>
          <input
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="http://192.168.1.10:9696"
          />
          <span className="field-hint">
            The Prowlarr base URL (no /api path). Trackarr mirrors every enabled Prowlarr indexer
            automatically.
          </span>
        </label>

        <label className="field">
          <span className="field-label">API key</span>
          <input
            type="password"
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            placeholder={config?.has_api_key ? "stored key kept if blank" : "Prowlarr API key"}
          />
        </label>

        <label className="field-checkbox">
          <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
          <span className="field-label">Sync Prowlarr indexers</span>
        </label>

        <div className="form-actions">
          <button
            className="btn"
            type="button"
            disabled={busy !== null}
            onClick={() => run("test")}
          >
            {busy === "test" ? "Testing…" : "Test"}
          </button>
          <button
            className="btn"
            type="button"
            disabled={busy !== null || !url.trim() || !config?.has_api_key}
            onClick={() => run("sync")}
          >
            {busy === "sync" ? "Syncing…" : "Sync now"}
          </button>
          <button
            className="btn btn-primary"
            type="button"
            disabled={busy !== null || !url.trim()}
            onClick={() => run("save")}
          >
            {busy === "save" ? "Saving…" : "Save Prowlarr"}
          </button>
        </div>
      </div>

      {config?.last_synced_at && (
        <p className="field-hint" style={{ marginTop: 10 }}>
          Last synced {formatDateTime(config.last_synced_at)}
          {config.last_indexer_count != null ? ` · ${config.last_indexer_count} indexers` : ""}
        </p>
      )}
      {config?.last_error && (
        <p className="alert alert-error" style={{ marginTop: 10 }}>
          {config.last_error}
        </p>
      )}
      {message && <Alert kind="success">{message}</Alert>}
      {error && <Alert kind="error">{error}</Alert>}
    </Panel>
  );
}
