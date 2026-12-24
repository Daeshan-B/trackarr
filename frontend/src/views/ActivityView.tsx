import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type HistoryEntry } from "../api";
import { errorMessage } from "../messages";
import { Alert, Empty, PageHeader, Panel } from "../components/ui";
import { formatDateTime } from "../format";
import { RefreshIcon } from "../components/Icons";

function userName(entry: HistoryEntry): string {
  if (!entry.user) return "System";
  return entry.user.display_name || entry.user.username;
}

export default function ActivityView() {
  const [entries, setEntries] = useState<HistoryEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [userFilter, setUserFilter] = useState("all");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setEntries(await api.history(200));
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

  const users = useMemo(() => {
    const seen = new Set<string>();
    for (const entry of entries) seen.add(userName(entry));
    return [...seen];
  }, [entries]);

  const filtered = useMemo(
    () => (userFilter === "all" ? entries : entries.filter((e) => userName(e) === userFilter)),
    [entries, userFilter],
  );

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
        <>
          <div className="toolbar">
            <label className="sort-select">
              User
              <select value={userFilter} onChange={(e) => setUserFilter(e.target.value)}>
                <option value="all">All users</option>
                {users.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <Panel>
            <ul className="history-list">
              {filtered.map((entry) => (
                <li key={entry.id}>
                  <span className={`badge badge-${entry.event}`}>{entry.event}</span>
                  <span>{entry.message}</span>
                  <span className="muted">{userName(entry)}</span>
                  <span className="muted"> {formatDateTime(entry.added_at)}</span>
                </li>
              ))}
            </ul>
          </Panel>
        </>
      )}
    </>
  );
}
