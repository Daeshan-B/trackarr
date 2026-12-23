import { useCallback, useEffect, useState } from "react";
import { api, type DatabasePage, type DatabaseRow, type DatabaseValue } from "../api";
import { errorMessage } from "../messages";
import ConfirmDialog from "./ConfirmDialog";
import DatabaseRowModal from "./DatabaseRowModal";
import { AlertIcon, SearchIcon } from "./Icons";
import { Alert, Empty, Panel } from "./ui";

const PAGE_SIZE = 50;

function label(name: string): string {
  return name.replace(/_/g, " ");
}

function display(value: DatabaseValue): string {
  if (value === null) return "—";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

/** Raw database access, behind a warning. */
export default function DatabasePanel() {
  const [accepted, setAccepted] = useState(false);

  if (!accepted) {
    return (
      <Panel title="Database">
        <div className="database-gate">
          <AlertIcon width={36} height={36} />
          <h3>Don’t touch this page unless you know what you’re doing</h3>
          <p>
            This page changes Trackarr’s database directly. A wrong edit can lose tracks, break
            downloads or stop Trackarr from working, and there is no undo button.
          </p>
          <p className="muted">
            Most changes are safer on the normal pages. Trackarr backs up the database before you
            change anything here.
          </p>
          <button type="button" className="btn btn-danger" onClick={() => setAccepted(true)}>
            I understand, continue
          </button>
        </div>
      </Panel>
    );
  }
  return <DatabaseBrowser />;
}

function DatabaseBrowser() {
  const [tables, setTables] = useState<{ name: string; rows: number }[]>([]);
  const [table, setTable] = useState("tracks");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<DatabasePage | null>(null);
  const [version, setVersion] = useState(0);
  const [editing, setEditing] = useState<DatabaseRow | null>(null);
  const [deleting, setDeleting] = useState<{
    row: DatabaseRow;
    impact: Record<string, number>;
  } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(() => setVersion((value) => value + 1), []);
  const closeEditor = useCallback(() => setEditing(null), []);
  const closeDelete = useCallback(() => setDeleting(null), []);

  function fail(err: unknown) {
    setError(errorMessage(err));
  }

  useEffect(() => {
    api.databaseTables().then(setTables).catch(fail);
  }, [version]);

  useEffect(() => {
    let stale = false;
    const timer = window.setTimeout(() => {
      api
        .databaseRows(table, search, offset, PAGE_SIZE)
        .then((next) => {
          if (stale) return;
          // Deleting the last row of the last page leaves it empty.
          if (next.rows.length === 0 && offset > 0) setOffset(Math.max(0, offset - PAGE_SIZE));
          setPage(next);
        })
        .catch((err) => {
          if (!stale) fail(err);
        });
    }, 200);
    return () => {
      stale = true;
      window.clearTimeout(timer);
    };
  }, [table, search, offset, version]);

  function openTable(name: string) {
    setTable(name);
    setSearch("");
    setOffset(0);
    setPage(null);
    setNotice(null);
    setError(null);
  }

  async function attempt(task: () => Promise<string | void>) {
    setNotice(null);
    setError(null);
    try {
      const message = await task();
      if (message) setNotice(message);
    } catch (err) {
      fail(err);
    }
  }

  const backup = () =>
    attempt(async () => `Saved config/backups/${(await api.backupDatabase()).file}`);

  const askDelete = (row: DatabaseRow) =>
    attempt(async () => {
      setDeleting({ row, impact: await api.databaseImpact(table, row.id) });
    });

  const confirmDelete = () => {
    if (!deleting) return;
    const { row } = deleting;
    setDeleting(null);
    attempt(async () => {
      await api.deleteDatabaseRow(table, row.id);
      reload();
      return `Deleted ${label(table)} #${row.id}.`;
    });
  };

  const impact = Object.entries(deleting?.impact ?? {})
    .map(([name, rows]) => `${rows} in ${label(name)}`)
    .join(", ");

  return (
    <>
      <Alert kind="warning">
        <AlertIcon />
        Changes apply immediately. Only edit this if you know what you’re doing.
      </Alert>
      {error && <Alert kind="error">{error}</Alert>}
      {notice && <Alert kind="success">{notice}</Alert>}

      <div className="toolbar">
        <select
          aria-label="Table"
          value={table}
          onChange={(event) => openTable(event.target.value)}
        >
          {tables.length === 0 && <option value={table}>{label(table)}</option>}
          {tables.map((item) => (
            <option key={item.name} value={item.name}>
              {label(item.name)} ({item.rows})
            </option>
          ))}
        </select>
        <label className="search-input">
          <SearchIcon />
          <input
            type="search"
            placeholder={`Search ${label(table)}…`}
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setOffset(0);
            }}
          />
        </label>
        <button type="button" className="btn" onClick={backup}>
          Back up now
        </button>
      </div>

      <Panel flush>
        {!page && !error && <p className="loading">Loading…</p>}
        {page && page.rows.length === 0 && <Empty>No rows found.</Empty>}
        {page && page.rows.length > 0 && (
          <div className="table-scroll">
            <table className="table database-table">
              <thead>
                <tr>
                  <th />
                  {page.columns.map((column) => (
                    <th key={column.name}>{column.name}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {page.rows.map((row) => (
                  <tr key={row.id}>
                    <td>
                      <div className="button-row database-actions">
                        <button
                          type="button"
                          className="btn btn-small"
                          onClick={() => setEditing(row)}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className="btn btn-small"
                          onClick={() => askDelete(row)}
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                    {page.columns.map((column) => (
                      <td
                        key={column.name}
                        className={row[column.name] === null ? "muted" : ""}
                        title={display(row[column.name])}
                      >
                        {display(row[column.name])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      {page && page.total > PAGE_SIZE && (
        <div className="button-row">
          <button
            type="button"
            className="btn btn-small"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
          >
            Previous
          </button>
          <span className="page-count">
            {offset + 1}–{Math.min(offset + PAGE_SIZE, page.total)} of {page.total}
          </span>
          <button
            type="button"
            className="btn btn-small"
            disabled={offset + PAGE_SIZE >= page.total}
            onClick={() => setOffset(offset + PAGE_SIZE)}
          >
            Next
          </button>
        </div>
      )}

      {editing && page && (
        <DatabaseRowModal
          table={table}
          columns={page.columns}
          row={editing}
          onClose={closeEditor}
          onSaved={() => {
            setEditing(null);
            setError(null);
            setNotice(`Saved ${label(table)} #${editing.id}.`);
            reload();
          }}
        />
      )}

      {deleting && (
        <ConfirmDialog
          title={`Delete ${label(table)} #${deleting.row.id}`}
          message={
            impact
              ? `This also deletes related rows: ${impact}. Music files and torrents are not touched.`
              : "No other rows are deleted. Music files and torrents are not touched."
          }
          onConfirm={confirmDelete}
          onCancel={closeDelete}
        />
      )}
    </>
  );
}
