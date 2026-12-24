import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type Track } from "../api";
import { useCan } from "../auth";
import { formatDate } from "../format";
import { describeSearch, errorMessage } from "../messages";
import ConfirmDialog from "../components/ConfirmDialog";
import SearchModal from "../components/SearchModal";
import SortHeader from "../components/SortHeader";
import { AlertIcon, PlusIcon, SearchIcon } from "../components/Icons";
import { Alert, Empty, PageHeader, Panel } from "../components/ui";
import {
  TRACK_SORTS,
  findSort,
  loadSort,
  saveSort,
  sortId,
  sortTracks,
  type TrackSort,
  type TrackSortKey,
} from "../trackSort";

type StatusFilter = "all" | "wanted" | "imported" | "skipped";

const FILTERS: Array<{ key: StatusFilter; label: string }> = [
  { key: "all", label: "All" },
  { key: "wanted", label: "Wanted" },
  { key: "imported", label: "Imported" },
  { key: "skipped", label: "Skipped" },
];

const COLUMNS: Array<{ key: TrackSortKey; label: string }> = [
  { key: "title", label: "Title" },
  { key: "artist", label: "Artist" },
  { key: "album", label: "Album" },
  { key: "status", label: "Status" },
  { key: "added", label: "Added" },
];

export default function TracksView({ onAddTrack }: { onAddTrack: () => void }) {
  const canRequest = useCan("request");
  const canDelete = useCan("delete");
  const [tracks, setTracks] = useState<Track[]>([]);
  const [sort, setSort] = useState<TrackSort>(loadSort);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [searchingWanted, setSearchingWanted] = useState(false);
  const [searchTrack, setSearchTrack] = useState<Track | null>(null);
  const [pendingDelete, setPendingDelete] = useState<Track | null>(null);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setTracks(await api.tracks());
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

  const filtered = useMemo(
    () => (statusFilter === "all" ? tracks : tracks.filter((t) => t.status === statusFilter)),
    [tracks, statusFilter],
  );

  const sorted = useMemo(() => sortTracks(filtered, sort), [filtered, sort]);

  function changeSort(next: TrackSort) {
    setSort(next);
    saveSort(next);
  }

  function sortByColumn(key: TrackSortKey) {
    if (key === sort.key) {
      changeSort({ key, dir: sort.dir === "asc" ? "desc" : "asc" });
    } else {
      changeSort({ key, dir: key === "added" ? "desc" : "asc" });
    }
  }

  async function autoSearch() {
    setSearchingWanted(true);
    setError(null);
    setNotice(null);
    try {
      const result = await api.searchWanted(true);
      setNotice(describeSearch(result));
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSearchingWanted(false);
    }
  }

  const cancelDelete = useCallback(() => setPendingDelete(null), []);

  async function confirmDelete() {
    if (!pendingDelete) return;
    const track = pendingDelete;
    setPendingDelete(null);
    setError(null);
    setNotice(null);
    try {
      await api.deleteTrack(track.id);
      setNotice(`Deleted “${track.title}”.`);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <>
      <PageHeader
        title="Tracks"
        actions={
          <>
            <span className="page-count">
              {statusFilter === "all"
                ? `${tracks.length} tracks`
                : `${filtered.length} ${statusFilter}`}
            </span>
            {canRequest && (
              <>
                <button className="btn" onClick={autoSearch} disabled={searchingWanted}>
                  <SearchIcon />
                  {searchingWanted ? "Searching…" : "Search wanted"}
                </button>
                <button className="btn btn-primary" onClick={onAddTrack}>
                  <PlusIcon />
                  Add track
                </button>
              </>
            )}
          </>
        }
      />

      {error && <Alert kind="error">{error}</Alert>}
      {notice && <Alert kind="success">{notice}</Alert>}
      {loading && <Panel>Loading…</Panel>}

      {!loading && tracks.length === 0 && !error && (
        <Panel>
          <Empty>
            <p>No tracks yet.</p>
            <p>Use “Add Track” to search MusicBrainz and add a song.</p>
          </Empty>
        </Panel>
      )}

      {!loading && tracks.length > 0 && (
        <div className="toolbar">
          <div className="filter-buttons">
            {FILTERS.map((filter) => (
              <button
                key={filter.key}
                type="button"
                className={`btn btn-small ${statusFilter === filter.key ? "btn-primary" : ""}`}
                onClick={() => setStatusFilter(filter.key)}
              >
                {filter.label}
              </button>
            ))}
          </div>
          <label className="sort-select">
            Sort by
            <select
              value={sortId(sort)}
              onChange={(event) => changeSort(findSort(event.target.value))}
            >
              {TRACK_SORTS.map((option) => (
                <option key={sortId(option)} value={sortId(option)}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}

      {!loading && tracks.length > 0 && (
        <Panel flush>
          <table className="table">
            <thead>
              <tr>
                {COLUMNS.map((column) => (
                  <SortHeader
                    key={column.key}
                    label={column.label}
                    sortKey={column.key}
                    active={sort.key === column.key}
                    dir={sort.dir}
                    onSort={sortByColumn}
                  />
                ))}
                <th />
              </tr>
            </thead>
            <tbody>
              {sorted.map((track) => (
                <tr key={track.id}>
                  <td>
                    {track.title}
                    {track.track_number ? (
                      <span className="muted"> · #{track.track_number}</span>
                    ) : null}
                  </td>
                  <td>{track.artist?.name ?? "—"}</td>
                  <td>{track.album?.title ?? "Single"}</td>
                  <td>
                    <span className={`badge badge-${track.status}`}>{track.status}</span>
                  </td>
                  <td>{formatDate(track.added_at)}</td>
                  <td className="row-actions">
                    {canRequest && (
                      <button className="btn btn-small" onClick={() => setSearchTrack(track)}>
                        Search
                      </button>
                    )}
                    {canDelete && (
                      <button className="btn btn-small" onClick={() => setPendingDelete(track)}>
                        Delete
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      )}

      {searchTrack && <SearchModal track={searchTrack} onClose={() => setSearchTrack(null)} />}

      {pendingDelete && (
        <ConfirmDialog
          title="Delete track"
          message={`Delete “${pendingDelete.title}” by ${
            pendingDelete.artist?.name ?? "Unknown Artist"
          } from Trackarr?`}
          confirmLabel={pendingDelete.file_path ? "Delete track and file" : "Delete track"}
          onConfirm={confirmDelete}
          onCancel={cancelDelete}
        >
          {pendingDelete.file_path ? (
            <>
              <Alert kind="warning">
                <AlertIcon />
                This also permanently deletes the music file. It can’t be undone.
              </Alert>
              <p className="muted delete-path">{pendingDelete.file_path}</p>
            </>
          ) : (
            <p className="muted">It has no music file yet.</p>
          )}
          <p className="muted">Anything in your download client is kept.</p>
        </ConfirmDialog>
      )}
    </>
  );
}
