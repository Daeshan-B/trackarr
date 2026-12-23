import { useCallback, useEffect, useState } from "react";
import { api, type Dashboard, type HistoryEntry } from "../api";
import { useCan } from "../auth";
import { Alert, Empty, PageHeader, Panel } from "../components/ui";

export default function DashboardView() {
  const canRequest = useCan("request");
  const canSettings = useCan("settings");
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [dash, recent] = await Promise.all([api.dashboard(), api.history(8)]);
      setDashboard(dash);
      setHistory(recent);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function run(action: string, fn: () => Promise<unknown>) {
    setBusy(action);
    setError(null);
    setMessage(null);
    try {
      const result = (await fn()) as Record<string, unknown>;
      if (action === "search-wanted" || action === "search-monitored") {
        const label =
          action === "search-monitored" ? "Monitored search complete" : "Search complete";
        setMessage(
          `${label}: ${result.searched} searched, ${result.found} found, ${result.grabbed} grabbed.`,
        );
      } else {
        setMessage(`${action} finished: ${JSON.stringify(result)}`);
      }
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  const stats = dashboard?.tracks;

  return (
    <>
      <PageHeader title="Dashboard" />

      {error && <Alert kind="error">{error}</Alert>}
      {message && <Alert kind="success">{message}</Alert>}

      <div className="stat-grid">
        <Stat label="Wanted" value={stats?.wanted ?? 0} />
        <Stat label="Monitored" value={stats?.monitored ?? 0} />
        <Stat label="Imported" value={stats?.imported ?? 0} />
        <Stat label="Total tracks" value={stats?.total ?? 0} />
        <Stat label="Artists" value={dashboard?.artists ?? 0} />
        <Stat label="Albums" value={dashboard?.albums ?? 0} />
        <Stat label="Indexers" value={dashboard?.indexers ?? 0} />
        <Stat label="Clients" value={dashboard?.download_clients ?? 0} />
      </div>

      <Panel title="Actions">
        <div className="button-row">
          <button
            className="btn"
            disabled={busy === "scan-imports" || !canRequest}
            onClick={() => run("scan-imports", api.scanImports)}
          >
            {busy === "scan-imports" ? "Scanning…" : "Scan imports"}
          </button>
          <button
            className="btn"
            disabled={busy === "search-wanted" || !canRequest}
            onClick={() => run("search-wanted", () => api.searchWanted(true))}
          >
            {busy === "search-wanted" ? "Searching…" : "Search wanted"}
          </button>
          <button
            className="btn"
            disabled={busy === "search-monitored" || !canRequest}
            onClick={() => run("search-monitored", api.searchMonitored)}
          >
            {busy === "search-monitored" ? "Searching…" : "Search monitored"}
          </button>
          <button
            className="btn"
            disabled={busy === "rss-sync" || !canRequest}
            onClick={() => run("rss-sync", api.rssSync)}
          >
            {busy === "rss-sync" ? "Syncing…" : "RSS sync"}
          </button>
          <button
            className="btn"
            disabled={busy === "refresh-metadata" || !canSettings}
            onClick={() => run("refresh-metadata", api.refreshMetadata)}
          >
            {busy === "refresh-metadata" ? "Cleaning…" : "Clean metadata"}
          </button>
        </div>
      </Panel>

      <Panel title="Recent Activity">
        {history.length === 0 ? (
          <Empty>Nothing yet.</Empty>
        ) : (
          <ul className="history-list">
            {history.map((entry) => (
              <li key={entry.id}>
                <span className={`badge badge-${entry.event}`}>{entry.event}</span>
                <span>{entry.message}</span>
                <span className="muted"> {new Date(entry.added_at).toLocaleString()}</span>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className="panel stat">
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}
