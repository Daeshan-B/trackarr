import { useCallback, useEffect, useState } from "react";
import { api, type Indexer, type IndexerTestResult } from "../api";
import { errorMessage } from "../messages";
import { formatDateTime } from "../format";
import ConfirmDialog from "../components/ConfirmDialog";
import ProwlarrPanel from "../components/ProwlarrPanel";
import { Alert, Empty, Panel } from "../components/ui";

type StatusKey = "online" | "error" | "disabled" | "untested";

function statusOf(indexer: Indexer): StatusKey {
  if (!indexer.enabled) return "disabled";
  if (indexer.last_error) return "error";
  if (indexer.last_checked_at) return "online";
  return "untested";
}

const STATUS_BADGE: Record<StatusKey, string> = {
  online: "badge-ok",
  error: "badge-error",
  disabled: "",
  untested: "badge-warning",
};

export default function IndexersView() {
  const [indexers, setIndexers] = useState<Indexer[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [testingId, setTestingId] = useState<number | null>(null);
  const [testResult, setTestResult] = useState<Record<number, IndexerTestResult>>({});
  const [pendingDelete, setPendingDelete] = useState<Indexer | null>(null);
  const [testingAll, setTestingAll] = useState(false);
  const [testAllNotice, setTestAllNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setIndexers(await api.indexers());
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

  async function test(indexer: Indexer) {
    setTestingId(indexer.id);
    setError(null);
    try {
      const result = await api.testIndexer(indexer.id);
      setTestResult((prev) => ({ ...prev, [indexer.id]: result }));
      setIndexers((prev) =>
        prev.map((item) =>
          item.id === indexer.id
            ? { ...item, last_error: null, last_checked_at: new Date().toISOString() }
            : item,
        ),
      );
    } catch (err) {
      const message = errorMessage(err);
      setIndexers((prev) =>
        prev.map((item) =>
          item.id === indexer.id
            ? { ...item, last_error: message, last_checked_at: new Date().toISOString() }
            : item,
        ),
      );
    } finally {
      setTestingId(null);
    }
  }

  async function testAll() {
    setTestingAll(true);
    setError(null);
    setTestAllNotice(null);
    try {
      const result = await api.testAllIndexers();
      setTestAllNotice(`${result.ok} online, ${result.failed} failed.`);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setTestingAll(false);
    }
  }

  async function confirmDelete() {
    if (!pendingDelete) return;
    const indexer = pendingDelete;
    setPendingDelete(null);
    try {
      await api.deleteIndexer(indexer.id);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  const managed = indexers.filter((indexer) => indexer.prowlarr_id != null);
  const manual = indexers.filter((indexer) => indexer.prowlarr_id == null);
  const online = managed.filter((indexer) => statusOf(indexer) === "online").length;
  const errored = managed.filter((indexer) => statusOf(indexer) === "error").length;

  function row(indexer: Indexer, canDelete: boolean) {
    const status = statusOf(indexer);
    const result = testResult[indexer.id];
    return (
      <li className="indexer-item" key={indexer.id}>
        <div className="indexer-item-main">
          <div className="indexer-item-head">
            <span className="indexer-name">{indexer.name}</span>
            <span className={`badge ${STATUS_BADGE[status]}`}>{status}</span>
          </div>
          <span className="indexer-meta">
            {indexer.url} · {indexer.has_api_key ? "API key set" : "no API key"}
            {indexer.last_checked_at ? ` · checked ${formatDateTime(indexer.last_checked_at)}` : ""}
          </span>
          {indexer.last_error && (
            <span className="indexer-error" title={indexer.last_error}>
              {indexer.last_error}
            </span>
          )}
          {result && (
            <span className="indexer-test">
              <span className="ok">✓ {result.server ?? "connected"}</span>
              <span>
                max {result.limits.max ?? "—"} · {result.categories.length} categories ·{" "}
                {result.search?.search?.available === "yes" ? "search supported" : "no search"}
              </span>
            </span>
          )}
        </div>
        <div className="indexer-item-actions">
          <button
            className="btn btn-small"
            disabled={testingId === indexer.id}
            onClick={() => test(indexer)}
          >
            {testingId === indexer.id ? "Testing…" : "Test"}
          </button>
          {canDelete && (
            <button className="btn btn-small" onClick={() => setPendingDelete(indexer)}>
              Delete
            </button>
          )}
        </div>
      </li>
    );
  }

  return (
    <>
      <ProwlarrPanel onSynced={load} />

      {error && <Alert kind="error">{error}</Alert>}
      {loading && <Panel>Loading…</Panel>}

      {!loading && indexers.length > 0 && (
        <div className="toolbar">
          <button className="btn" onClick={testAll} disabled={testingAll}>
            {testingAll ? "Testing…" : "Test all"}
          </button>
          {testAllNotice && <span className="page-count">{testAllNotice}</span>}
        </div>
      )}

      {!loading && indexers.length === 0 && !error && (
        <Panel>
          <Empty>
            <p>No indexers yet.</p>
            <p>Configure Prowlarr above to import its indexers.</p>
          </Empty>
        </Panel>
      )}

      {!loading && managed.length > 0 && (
        <Panel title={`Prowlarr indexers (${managed.length})`} flush>
          {(online > 0 || errored > 0) && (
            <div className="indexer-summary">
              <span className="badge badge-ok">{online} online</span>
              {errored > 0 && <span className="badge badge-error">{errored} error</span>}
            </div>
          )}
          <ul className="indexer-list">{managed.map((indexer) => row(indexer, false))}</ul>
        </Panel>
      )}

      {!loading && manual.length > 0 && (
        <Panel title={`Other indexers (${manual.length})`} flush>
          <ul className="indexer-list">{manual.map((indexer) => row(indexer, true))}</ul>
        </Panel>
      )}

      {pendingDelete && (
        <ConfirmDialog
          title="Delete indexer"
          message={`Delete “${pendingDelete.name}”? This only removes it from Trackarr; Prowlarr is unchanged.`}
          confirmLabel="Delete"
          onConfirm={confirmDelete}
          onCancel={() => setPendingDelete(null)}
        />
      )}
    </>
  );
}
