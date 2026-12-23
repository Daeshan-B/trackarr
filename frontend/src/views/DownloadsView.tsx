import { useEffect, useState } from "react";
import { api, type Download, type Downloads, type DownloadStatus } from "../api";
import { Alert, Empty, PageHeader, Panel } from "../components/ui";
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

function isFinished(item: Download): boolean {
  return item.status === "completed" || item.status === "imported";
}

function songTitle(item: Download): string {
  if (item.tracks.length === 0) return item.name;
  const titles = item.tracks.map((track) => track.title).join(", ");
  return [item.tracks[0].artist?.name, titles].filter(Boolean).join(" – ");
}

function TrackCell({ item }: { item: Download }) {
  return (
    <td className="download-name">
      <div className="download-title" title={songTitle(item)}>
        {songTitle(item)}
      </div>
      {item.tracks.length > 0 && (
        <div className="download-release muted" title={item.name}>
          {item.name}
        </div>
      )}
      {item.message && <div className="download-message">{item.message}</div>}
    </td>
  );
}

function SeedingTable({ items }: { items: Download[] }) {
  return (
    <div className="table-scroll">
      <table className="table downloads-table">
        <thead>
          <tr>
            <th>Track</th>
            <th>Status</th>
            <th>Upload speed</th>
            <th>Uploaded</th>
            <th title="Uploaded compared to downloaded">Ratio</th>
            <th>Peers</th>
            <th>Size</th>
            <th>Client</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={`${item.client}-${item.id}`}>
              <TrackCell item={item} />
              <td>
                <div className="button-row">
                  <span className="badge badge-info">Seeding</span>
                  {item.status === "imported" && (
                    <span className="badge badge-imported">Imported</span>
                  )}
                </div>
              </td>
              <td className="nowrap">
                {item.upload_speed > 0 ? `${formatSize(item.upload_speed)}/s` : "Idle"}
              </td>
              <td className="nowrap">{item.uploaded > 0 ? formatSize(item.uploaded) : "—"}</td>
              <td className="nowrap">{item.ratio === null ? "—" : item.ratio.toFixed(2)}</td>
              <td className="nowrap">{item.peers ?? "—"}</td>
              <td className="nowrap">{formatSize(item.size)}</td>
              <td className="muted">{item.client}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DownloadTable({ items, finished }: { items: Download[]; finished: boolean }) {
  return (
    <div className="table-scroll">
      <table className="table downloads-table">
        <thead>
          <tr>
            <th>Track</th>
            <th>Status</th>
            {!finished && <th>Progress</th>}
            {!finished && <th>Speed</th>}
            {!finished && <th>Time left</th>}
            {!finished && <th>Seeds / Peers</th>}
            <th>Size</th>
            <th>Client</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => {
            const status = STATUS[item.status];
            // Rounded down so 99.6% never reads as finished.
            const percent = Math.floor(item.progress * 100);
            return (
              <tr key={`${item.client}-${item.id}`}>
                <TrackCell item={item} />
                <td>
                  <span className={`badge ${status.badge}`}>{status.label}</span>
                </td>
                {!finished && (
                  <td>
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
                  </td>
                )}
                {!finished && (
                  <td className="nowrap">{item.speed > 0 ? `${formatSize(item.speed)}/s` : "—"}</td>
                )}
                {!finished && <td className="nowrap">{formatDuration(item.eta)}</td>}
                {!finished && (
                  <td className="nowrap">
                    {item.seeds === null ? "—" : `${item.seeds} / ${item.peers ?? 0}`}
                  </td>
                )}
                <td className="nowrap">
                  {finished
                    ? formatSize(item.size)
                    : item.size > 0
                      ? `${formatSize(item.downloaded)} of ${formatSize(item.size)}`
                      : "—"}
                </td>
                <td className="muted">{item.client}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default function DownloadsView() {
  const [data, setData] = useState<Downloads | null>(null);
  const [error, setError] = useState<string | null>(null);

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
          setError(err instanceof Error ? err.message : String(err));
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

  const items = data?.items ?? [];
  const active = items.filter((item) => !isFinished(item));
  const seeding = items.filter((item) => isFinished(item) && item.seeding);
  const finished = items.filter((item) => isFinished(item) && !item.seeding);
  const speed = active.reduce((total, item) => total + item.speed, 0);
  const uploadSpeed = items.reduce((total, item) => total + item.upload_speed, 0);

  return (
    <>
      <PageHeader
        title="Downloads"
        actions={
          data && (
            <span className="page-count">
              {active.length} active
              {speed > 0 ? ` · ↓ ${formatSize(speed)}/s` : ""} · {seeding.length} seeding
              {uploadSpeed > 0 ? ` · ↑ ${formatSize(uploadSpeed)}/s` : ""}
            </span>
          )
        }
      />

      {error && <Alert kind="error">Could not refresh downloads: {error}</Alert>}
      {data?.errors.map((item) => (
        <Alert kind="error" key={item.client}>
          {item.client}: {item.message}
        </Alert>
      ))}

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

      {active.length > 0 && (
        <Panel title="Active" flush>
          <DownloadTable items={active} finished={false} />
        </Panel>
      )}

      {seeding.length > 0 && (
        <Panel title="Seeding" flush>
          <SeedingTable items={seeding} />
        </Panel>
      )}

      {finished.length > 0 && (
        <Panel title="Finished" flush>
          <DownloadTable items={finished} finished />
        </Panel>
      )}
    </>
  );
}
