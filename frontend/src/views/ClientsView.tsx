import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type DownloadClient, type DownloadClientTestResult } from "../api";
import ConfirmDialog from "../components/ConfirmDialog";
import { Alert, Empty, PageHeader, Panel } from "../components/ui";
import { PlusIcon } from "../components/Icons";

const EMPTY = {
  type: "qbittorrent",
  name: "",
  host: "",
  port: "",
  base_url: "",
  username: "",
  password: "",
  api_key: "",
  category: "trackarr",
  remote_path: "",
  enabled: true,
};

export default function ClientsView({ embedded = false }: { embedded?: boolean }) {
  const [clients, setClients] = useState<DownloadClient[]>([]);
  const [form, setForm] = useState({ ...EMPTY });
  const [editingId, setEditingId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [testingId, setTestingId] = useState<number | null>(null);
  const [testResult, setTestResult] = useState<Record<number, DownloadClientTestResult>>({});
  const [formTesting, setFormTesting] = useState(false);
  const [formTestMessage, setFormTestMessage] = useState<string | null>(null);
  const [formTestOk, setFormTestOk] = useState<boolean | null>(null);
  const [pendingDelete, setPendingDelete] = useState<DownloadClient | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setClients(await api.clients());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  function resetForm() {
    setForm({ ...EMPTY });
    setEditingId(null);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const payload = {
        type: form.type,
        name: form.name,
        host: form.host,
        category: form.category,
        remote_path: form.remote_path.trim() || null,
        enabled: form.enabled,
        port: form.port ? Number(form.port) : null,
        base_url: form.base_url || null,
        username: form.username || null,
        // Saved secrets are never sent to the browser, so blank means unchanged.
        password: form.password || (editingId === null ? null : undefined),
        api_key: form.api_key || (editingId === null ? null : undefined),
      };
      if (editingId === null) {
        await api.createClient(payload);
        setNotice("Download client added.");
      } else {
        await api.updateClient(editingId, payload);
        setNotice("Download client updated.");
      }
      resetForm();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  function edit(client: DownloadClient) {
    setEditingId(client.id);
    setForm({
      type: client.type,
      name: client.name,
      host: client.host,
      port: client.port ? String(client.port) : "",
      base_url: client.base_url ?? "",
      username: client.username ?? "",
      password: "",
      api_key: "",
      category: client.category,
      remote_path: client.remote_path ?? "",
      enabled: client.enabled,
    });
  }

  function remove(client: DownloadClient) {
    setPendingDelete(client);
  }

  async function confirmDelete() {
    if (!pendingDelete) return;
    const client = pendingDelete;
    setPendingDelete(null);
    try {
      await api.deleteClient(client.id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function test(client: DownloadClient) {
    setTestingId(client.id);
    setError(null);
    try {
      const result = await api.testClient(client.id);
      setTestResult((prev) => ({ ...prev, [client.id]: result }));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setTestingId(null);
    }
  }

  async function testForm() {
    setFormTesting(true);
    setFormTestOk(null);
    setFormTestMessage(null);
    try {
      const result = await api.testClientConfig({
        type: form.type,
        name: form.name,
        host: form.host,
        category: form.category,
        enabled: form.enabled,
        port: form.port ? Number(form.port) : null,
        base_url: form.base_url || null,
        username: form.username || null,
        password: form.password || null,
        api_key: form.api_key || null,
      });
      setFormTestOk(true);
      setFormTestMessage(`Connected · version ${result.version ?? "unknown"}`);
    } catch (err) {
      setFormTestOk(false);
      setFormTestMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setFormTesting(false);
    }
  }

  return (
    <>
      {!embedded && (
        <PageHeader
          title="Download Clients"
          actions={<span className="page-count">{clients.length}</span>}
        />
      )}

      <Panel title={editingId === null ? "Add Client" : "Edit Client"}>
        <form onSubmit={submit}>
          <div className="form-grid">
            <label className="field">
              <span className="field-label">Type</span>
              <select
                value={form.type}
                onChange={(e) => setForm({ ...form, type: e.target.value })}
              >
                <option value="qbittorrent">qBittorrent</option>
                <option value="sabnzbd">SABnzbd</option>
              </select>
            </label>
            <label className="field">
              <span className="field-label">Name</span>
              <input
                type="text"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                required
              />
            </label>
            <label className="field">
              <span className="field-label">Host</span>
              <input
                type="text"
                value={form.host}
                onChange={(e) => setForm({ ...form, host: e.target.value })}
                placeholder="qbittorrent"
                required
              />
            </label>
            <label className="field">
              <span className="field-label">Port</span>
              <input
                type="number"
                value={form.port}
                onChange={(e) => setForm({ ...form, port: e.target.value })}
                placeholder="8080"
              />
            </label>
            <label className="field">
              <span className="field-label">Base URL (optional)</span>
              <input
                type="text"
                value={form.base_url}
                onChange={(e) => setForm({ ...form, base_url: e.target.value })}
                placeholder="http://host:port/subfolder"
              />
            </label>
            <label className="field">
              <span className="field-label">Username</span>
              <input
                type="text"
                value={form.username}
                onChange={(e) => setForm({ ...form, username: e.target.value })}
              />
            </label>
            <label className="field">
              <span className="field-label">Password</span>
              <input
                type="password"
                value={form.password}
                placeholder={editingId === null ? "" : "Unchanged"}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
              />
            </label>
            <label className="field">
              <span className="field-label">API key</span>
              <input
                type="password"
                value={form.api_key}
                placeholder={editingId === null ? "" : "Unchanged"}
                onChange={(e) => setForm({ ...form, api_key: e.target.value })}
              />
            </label>
            <label className="field">
              <span className="field-label">Category</span>
              <input
                type="text"
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
              />
            </label>
            <label className="field field-wide">
              <span className="field-label">Download folder on the client (optional)</span>
              <input
                type="text"
                value={form.remote_path}
                onChange={(e) => setForm({ ...form, remote_path: e.target.value })}
                placeholder="/Users/me/Trackarr/downloads"
              />
              <span className="field-hint">
                Needed when Trackarr runs in Docker and the client does not. Enter the
                real location of the folder Trackarr sees as /downloads.
              </span>
            </label>
            <label className="field-checkbox">
              <input
                type="checkbox"
                checked={form.enabled}
                onChange={(e) => setForm({ ...form, enabled: e.target.checked })}
              />
              <span className="field-label">Enabled</span>
            </label>
            <div className="form-actions">
              <button
                className="btn"
                type="button"
                disabled={formTesting || !form.name.trim() || !form.host.trim()}
                onClick={testForm}
              >
                {formTesting ? "Testing…" : "Test"}
              </button>
              <button className="btn btn-primary" type="submit">
                <PlusIcon />
                {editingId === null ? "Add client" : "Save client"}
              </button>
              {editingId !== null && (
                <button className="btn" type="button" onClick={resetForm}>
                  Cancel
                </button>
              )}
            </div>
          </div>
        </form>
        {formTestOk !== null && formTestMessage && (
          <Alert kind={formTestOk ? "success" : "error"}>{formTestMessage}</Alert>
        )}
      </Panel>

      {error && <Alert kind="error">{error}</Alert>}
      {notice && <Alert kind="info">{notice}</Alert>}
      {loading && <Panel>Loading…</Panel>}

      {!loading && clients.length === 0 && !error && (
        <Panel>
          <Empty>
            <p>No download clients configured.</p>
            <p>Add qBittorrent or SABnzbd to send grabbed releases.</p>
          </Empty>
        </Panel>
      )}

      {!loading &&
        clients.map((client) => {
          const result = testResult[client.id];
          return (
            <Panel
              key={client.id}
              title={<span className="indexer-name">{client.name}</span>}
              actions={
                <div className="indexer-actions">
                  <button
                    className="btn btn-small"
                    disabled={testingId === client.id}
                    onClick={() => test(client)}
                  >
                    {testingId === client.id ? "Testing…" : "Test"}
                  </button>
                  <button className="btn btn-small" onClick={() => edit(client)}>
                    Edit
                  </button>
                  <button className="btn btn-small" onClick={() => remove(client)}>
                    Delete
                  </button>
                </div>
              }
            >
              <div className="indexer-meta">
                <span className={`badge ${client.enabled ? "badge-ok" : "badge-error"}`}>
                  {client.enabled ? "enabled" : "disabled"}
                </span>
                <span>
                  {client.type} · {client.host}
                  {client.port ? `:${client.port}` : ""}
                </span>
                <span>category {client.category}</span>
                {client.remote_path && <span>saves to {client.remote_path}</span>}
                <span>{client.has_password ? "password set" : "no password"}</span>
                <span>{client.has_api_key ? "API key set" : "no API key"}</span>
              </div>
              {result && (
                <div className="indexer-test">
                  <span className="ok">✓ connected</span>
                  <span>version {result.version ?? "unknown"}</span>
                </div>
              )}
            </Panel>
          );
        })}

      {pendingDelete && (
        <ConfirmDialog
          title="Delete download client"
          message={`Delete “${pendingDelete.name}”? Grabbed releases will no longer be sent to it.`}
          confirmLabel="Delete"
          onConfirm={confirmDelete}
          onCancel={() => setPendingDelete(null)}
        />
      )}
    </>
  );
}
