import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type Download, type Downloads, type DownloadStatus } from "../api";
import { errorMessage } from "../messages";
import { useCan } from "../auth";
import ConfirmDialog from "../components/ConfirmDialog";
import { AlertIcon, SearchIcon } from "../components/Icons";
import SeedNotice from "../components/SeedNotice";
import SortHeader from "../components/SortHeader";
import { Alert, Empty, PageHeader, Panel } from "../components/ui";
import {
  GROUPS,
  SORTS,
  albumTitle,
  artistName,
  defaultDir,
  groupDownloads,
  isFinished,
  loadLayout,
  saveLayout,
  songTitle,
  type DownloadSort,
  type DownloadSortKey,
  type GroupBy,
} from "../downloadGroups";
import { formatDuration, formatSize } from "../format";

const POLL_MS = 3000;

const STATUS: Record<DownloadStatus, { label: string; badge: string }> = {
  downloading: { label: "Downloading", badge: "badge-info" },
  stalled: { label: "Stalled", badge: "badge-warning" },
  metadata: { label: "Fetching info", badge: "badge-info" },
  queued: { label: "Queued", badge: "badge-queued" },
  paused: { label: "Paused", badge: "" },
  checking: { label: "Processing", badge: "badge-info" },
  completed: { label: "Downloaded", badge: "badge-ok" },
  imported: { label: "Imported", badge: "badge-imported" },
  error: { label: "Error", badge: "badge-error" },
};

const COLUMNS: Array<{ key: DownloadSortKey; label: string }> = [
  { key: "name", label: "Song" },
  { key: "status", label: "Status" },
  { key: "progress", label: "Progress" },
  { key: "speed", label: "Speed" },
  { key: "ratio", label: "Shared" },
  { key: "size", label: "Size" },
];

function speedText(item: Download): string {
  const parts = [];
  if (item.speed > 0) parts.push(`↓ ${formatSize(item.speed)}/s`);
  if (item.upload_speed > 0) parts.push(`↑ ${formatSize(item.upload_speed)}/s`);
  return parts.join(" ") || (item.seeding ? "Idle" : "—");
}

function peersText(item: Download): string | null {
  if (item.seeds === null || (isFinished(item) && !item.seeding)) return null;
  const peers = `${item.peers ?? 0} ${item.peers === 1 ? "peer" : "peers"}`;
  if (item.seeding) return peers;
  return `${item.seeds} ${item.seeds === 1 ? "seed" : "seeds"} · ${peers}`;
}

function DownloadRow({
  item,
  retrying,
  onRetry,
  onRemove,
}: {
  item: Download;
  retrying: boolean;
  onRetry: (item: Download) => void;
  onRemove: (item: Download) => void;
}) {
  const canRequest = useCan("request");
  const canDelete = useCan("delete");
  const status = STATUS[item.status];
  const finished = isFinished(item);
  // Rounded down so 99.6% never reads as finished.
  const percent = Math.floor(item.progress * 100);
  const peers = peersText(item);
  const credit = [artistName(item), albumTitle(item)].filter(Boolean).join(" · ");
  const release = `${item.name} (${item.client})`;

  return (
    <tr>
      <td className="download-name">
        <div className="download-title" title={songTitle(item)}>
          {songTitle(item)}
        </div>
        <div className="download-release muted" title={release}>
          {credit || item.client}
        </div>
        {item.message && <div className="download-message">{item.message}</div>}
      </td>
      <td>
        <div className="download-badges">
          <span className={`badge ${status.badge}`}>{status.label}</span>
          {item.seeding && <span className="badge badge-info">Seeding</span>}
        </div>
      </td>
      <td>
        {finished ? (
          <span className="muted">Done</span>
        ) : (
          <>
            <div className="progress-cell">
              <div
                className={`progress progress-${item.status}`}
                role="progressbar"
                aria-label={`Progress of ${songTitle(item)}`}
                aria-valuenow={percent}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <div className="progress-fill" style={{ width: `${percent}%` }} />
              </div>
              <span>{percent}%</span>
            </div>
            {item.eta !== null && (
              <div className="download-detail muted">{formatDuration(item.eta)} left</div>
            )}
          </>
        )}
      </td>
      <td className="nowrap">
        {speedText(item)}
        {peers && <div className="download-detail muted">{peers}</div>}
      </td>
      <td className="nowrap">
        {item.uploaded > 0 ? formatSize(item.uploaded) : "—"}
        {item.uploaded > 0 && item.ratio !== null && (
          <div className="download-detail muted">ratio {item.ratio.toFixed(2)}</div>
        )}
      </td>
      <td className="nowrap">{item.size > 0 ? formatSize(item.size) : "—"}</td>
      <td>
        <div className="row-actions">
          {canRequest && !finished && item.tracks.length > 0 && (
            <button
              type="button"
              className="btn btn-small"
              disabled={retrying}
              title="Look for another release and switch to it"
              onClick={() => onRetry(item)}
            >
              {retrying ? "Searching…" : "Try another"}
            </button>
          )}
          {canDelete && (
            <button type="button" className="btn btn-small" onClick={() => onRemove(item)}>
              {finished ? "Remove" : "Cancel"}
            </button>
          )}
        </div>
      </td>
    </tr>
  );
}

/** Live downloads, refreshed every few seconds. */
export default function DownloadsView() {
  const [data, setData] = useState<Downloads | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [layout, setLayout] = useState(loadLayout);
  const [search, setSearch] = useState("");
  const [retrying, setRetrying] = useState<string[]>([]);
  const [removing, setRemoving] = useState<Download | null>(null);
  const [deleteFiles, setDeleteFiles] = useState(true);

  useEffect(() => {
    let stopped = false;
    let timer: number | undefined;

    async function poll() {
      if (!document.hidden) {
        try {
          const next = await api.downloads();
          if (stopped) return;
          setData(next);
          setError(null);
        } catch (err) {
          if (stopped) return;
          setError(errorMessage(err));
        }
      }
      timer = window.setTimeout(poll, POLL_MS);
    }

    poll();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, []);

  const items = useMemo(() => data?.items ?? [], [data]);
  const groups = useMemo(
    () => groupDownloads(items, layout.groupBy, layout.sort, search),
    [items, layout, search],
  );
  const active = items.filter((item) => !isFinished(item)).length;
  const seeding = items.filter((item) => item.seeding).length;
  const speed = items.reduce((total, item) => total + item.speed, 0);
  const uploadSpeed = items.reduce((total, item) => total + item.upload_speed, 0);

  function changeLayout(change: { groupBy?: GroupBy; sort?: DownloadSort }) {
    const next = { ...layout, ...change };
    setLayout(next);
    saveLayout(next);
  }

  function sortByColumn(key: DownloadSortKey) {
    const { sort } = layout;
    const dir = key !== sort.key ? defaultDir(key) : sort.dir === "asc" ? "desc" : "asc";
    changeLayout({ sort: { key, dir } });
  }

  async function retry(item: Download) {
    setRetrying((prev) => [...prev, item.id]);
    setNotice(null);
    setActionError(null);
    try {
      const { message } = await api.retryDownload(item);
      setNotice(`${songTitle(item)}: ${message}`);
    } catch (err) {
      setActionError(errorMessage(err));
    } finally {
      setRetrying((prev) => prev.filter((id) => id !== item.id));
    }
  }

  const cancelRemove = useCallback(() => setRemoving(null), []);

  async function confirmRemove() {
    if (!removing) return;
    const item = removing;
    setRemoving(null);
    setNotice(null);
    setActionError(null);
    try {
      await api.removeDownload(item, deleteFiles);
      setData((prev) =>
        prev
          ? {
              ...prev,
              items: prev.items.filter(
                (other) => other.id !== item.id || other.client_id !== item.client_id,
              ),
            }
          : prev,
      );
      setNotice(`Removed “${songTitle(item)}” from ${item.client}.`);
    } catch (err) {
      setActionError(errorMessage(err));
    }
  }

  return (
    <>
      <PageHeader
        title="Downloads"
        actions={
          data && (
            <span className="page-count">
              {active} active
              {speed > 0 ? ` · ↓ ${formatSize(speed)}/s` : ""} · {seeding} seeding
              {uploadSpeed > 0 ? ` · ↑ ${formatSize(uploadSpeed)}/s` : ""}
            </span>
          )
        }
      />

      {error && <Alert kind="error">Could not refresh downloads: {error}</Alert>}
      {actionError && <Alert kind="error">{actionError}</Alert>}
      {notice && <Alert kind="success">{notice}</Alert>}
      {data?.errors.map((item) => (
        <Alert kind="error" key={item.client}>
          {item.client}: {item.message}
        </Alert>
      ))}

      <SeedNotice />

      {!data && !error && <Panel>Loading…</Panel>}

      {data && data.clients === 0 && (
        <Panel>
          <Empty>
            <p>No download client is enabled.</p>
            <p>Add one in Settings → Download Clients.</p>
          </Empty>
        </Panel>
      )}

      {data && data.clients > 0 && items.length === 0 && data.errors.length === 0 && (
        <Panel>
          <Empty>
            <p>Nothing is downloading.</p>
            <p>Releases you grab appear here with live progress.</p>
          </Empty>
        </Panel>
      )}

      {items.length > 0 && (
        <div className="toolbar">
          <label className="search-input">
            <SearchIcon />
            <input
              type="search"
              placeholder="Filter by song, artist or album…"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </label>
          <label className="sort-select">
            Group by
            <select
              value={layout.groupBy}
              onChange={(event) => changeLayout({ groupBy: event.target.value as GroupBy })}
            >
              {GROUPS.map((option) => (
                <option key={option.key} value={option.key}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          <label className="sort-select">
            Sort by
            <select
              value={layout.sort.key}
              onChange={(event) => {
                const key = event.target.value as DownloadSortKey;
                changeLayout({ sort: { key, dir: defaultDir(key) } });
              }}
            >
              {SORTS.map((option) => (
                <option key={option.key} value={option.key}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}

      {items.length > 0 && groups.length === 0 && (
        <Panel>
          <Empty>No downloads match your filter.</Empty>
        </Panel>
      )}

      {groups.map((group) => (
        <Panel
          key={group.title}
          title={group.title}
          actions={<span className="page-count">{group.items.length}</span>}
          flush
        >
          <div className="table-scroll">
            <table className="table downloads-table">
              <thead>
                <tr>
                  {COLUMNS.map((column) => (
                    <SortHeader
                      key={column.key}
                      label={column.label}
                      sortKey={column.key}
                      active={layout.sort.key === column.key}
                      dir={layout.sort.dir}
                      onSort={sortByColumn}
                    />
                  ))}
                  <th />
                </tr>
              </thead>
              <tbody>
                {group.items.map((item) => (
                  <DownloadRow
                    key={`${item.client_id}-${item.id}`}
                    item={item}
                    retrying={retrying.includes(item.id)}
                    onRetry={retry}
                    onRemove={(next) => {
                      // Half a file is useless; a finished one can still be seeded.
                      setDeleteFiles(!isFinished(next));
                      setRemoving(next);
                    }}
                  />
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      ))}

      {removing && (
        <ConfirmDialog
          title={isFinished(removing) ? "Remove download" : "Cancel download"}
          message={`Remove “${songTitle(removing)}” from ${removing.client}?${
            removing.seeding ? " It stops seeding." : ""
          }`}
          confirmLabel="Remove"
          onConfirm={confirmRemove}
          onCancel={cancelRemove}
        >
          {isFinished(removing) && (
            <Alert kind="warning">
              <AlertIcon />
              Better not. You need this torrent to get more songs from the album. To stop sharing
              it, stop it in qBittorrent instead.
            </Alert>
          )}
          <label className="field-checkbox confirm-option">
            <input
              type="checkbox"
              checked={deleteFiles}
              onChange={(event) => setDeleteFiles(event.target.checked)}
            />
            <span>Also delete the downloaded files</span>
          </label>
          {removing.status === "completed" && deleteFiles && (
            <Alert kind="warning">
              <AlertIcon />
              This has not been imported into your music library yet.
            </Alert>
          )}
          <p className="muted">Songs already in your music library are kept.</p>
        </ConfirmDialog>
      )}
    </>
  );
}
