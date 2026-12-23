import { useCallback, useEffect, useState } from "react";
import { api, type HistoryEntry } from "../api";
import { errorMessage } from "../messages";
import { Alert, Empty, PageHeader, Panel } from "../components/ui";
import { formatDateTime } from "../format";
import { RefreshIcon } from "../components/Icons";

export default function ActivityView() {
  const [entries, setEntries] = useState<HistoryEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setEntries(await api.history(100));
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <>
      <PageHeader
        title="Activity"
        actions={
          <button className="btn btn-small" onClick={load}>
            <RefreshIcon /> Refresh
          </button>
        }
      />

      {error && <Alert kind="error">{error}</Alert>}
      {loading && <Panel>Loading…</Panel>}

      {!loading && entries.length === 0 && (
        <Panel>
          <Empty>No activity yet.</Empty>
        </Panel>
      )}

      {!loading && entries.length > 0 && (
        <Panel>
          <ul className="history-list">
            {entries.map((entry) => (
              <li key={entry.id}>
                <span className={`badge badge-${entry.event}`}>{entry.event}</span>
                <span>{entry.message}</span>
                <span className="muted"> {formatDateTime(entry.added_at)}</span>
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </>
  );
}
