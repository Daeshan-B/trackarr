import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type AlbumSummary } from "../api";
import { useCan } from "../auth";
import AlbumModal from "../components/AlbumModal";
import ConfirmDialog from "../components/ConfirmDialog";
import { AlbumIcon, AlertIcon, SearchIcon, TrashIcon } from "../components/Icons";
import { Alert, Empty, PageHeader, Panel } from "../components/ui";

function coverUrl(mbid: string | null): string | null {
  if (!mbid) return null;
  return `https://coverartarchive.org/release/${mbid}/front-250`;
}

function AlbumCover({ mbid, title }: { mbid: string | null; title: string }) {
  const [failed, setFailed] = useState(false);
  const url = coverUrl(mbid);
  if (!url || failed) {
    return (
      <span className="album-cover album-cover-placeholder">
        <AlbumIcon width={36} height={36} />
      </span>
    );
  }
  return (
    <img
      className="album-cover"
      src={url}
      alt={title}
      loading="lazy"
      onError={() => setFailed(true)}
    />
  );
}

export default function AlbumsView() {
  const canDelete = useCan("delete");
  const [albums, setAlbums] = useState<AlbumSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [type, setType] = useState("all");
  const [openAlbum, setOpenAlbum] = useState<AlbumSummary | null>(null);
  const [pendingDelete, setPendingDelete] = useState<AlbumSummary | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setAlbums(await api.albums());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  const closeAlbum = useCallback(() => setOpenAlbum(null), []);
  const cancelDelete = useCallback(() => setPendingDelete(null), []);

  async function confirmDelete() {
    if (!pendingDelete) return;
    const album = pendingDelete;
    setPendingDelete(null);
    setError(null);
    setNotice(null);
    try {
      await api.deleteAlbum(album.id);
      setNotice(`Deleted “${album.title}”.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  useEffect(() => {
    load();
  }, [load]);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return albums.filter((album) => {
      if (type !== "all" && (album.album_type || "").toLowerCase() !== type) {
        return false;
      }
      if (!needle) return true;
      return (
        album.title.toLowerCase().includes(needle) ||
        (album.artist?.name ?? "").toLowerCase().includes(needle)
      );
    });
  }, [albums, query, type]);

  return (
    <>
      <PageHeader
        title="Albums"
        actions={<span className="page-count">{albums.length} albums</span>}
      />

      {error && <Alert kind="error">{error}</Alert>}
      {notice && <Alert kind="success">{notice}</Alert>}

      <div className="toolbar">
        <label className="search-input">
          <SearchIcon />
          <input
            type="search"
            placeholder="Filter by album or artist…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <select value={type} onChange={(event) => setType(event.target.value)}>
          <option value="all">All types</option>
          <option value="album">Albums</option>
          <option value="single">Singles</option>
          <option value="ep">EPs</option>
        </select>
      </div>

      {loading && <Panel>Loading…</Panel>}

      {!loading && filtered.length === 0 && !error && (
        <Panel>
          <Empty>
            <p>No albums found.</p>
            <p>Albums appear here as you add tracks.</p>
          </Empty>
        </Panel>
      )}

      <div className="album-grid">
        {filtered.map((album) => {
          return (
            <div className="album-card" key={album.id}>
              <button
                className="album-card-main"
                type="button"
                onClick={() => setOpenAlbum(album)}
              >
                <AlbumCover mbid={album.mbid} title={album.title} />
                <span className="album-card-info">
                  <span className="album-card-title">{album.title}</span>
                  <span className="album-card-artist">
                    {album.artist?.name ?? "Unknown Artist"}
                  </span>
                  <span className="album-card-meta">
                    {album.year ?? "—"} · {album.album_type} · {album.track_count} tracks
                  </span>
                  <span className="album-card-badges">
                    {album.wanted_count > 0 && (
                      <span className="badge badge-warning">
                        {album.wanted_count} wanted
                      </span>
                    )}
                    {album.imported_count > 0 && (
                      <span className="badge badge-ok">
                        {album.imported_count} imported
                      </span>
                    )}
                    {album.has_torrent && (
                      <span className="badge badge-info">more songs</span>
                    )}
                    {album.wanted_count === 0 &&
                      album.imported_count === 0 &&
                      !album.has_torrent && <span className="badge">no tracks</span>}
                  </span>
                </span>
              </button>
              {canDelete && (
                <button
                  className="album-delete"
                  type="button"
                  title="Delete album"
                  aria-label={`Delete ${album.title}`}
                  onClick={() => setPendingDelete(album)}
                >
                  <TrashIcon />
                </button>
              )}
            </div>
          );
        })}
      </div>

      {pendingDelete && (
        <ConfirmDialog
          title="Delete album"
          message={`Delete “${pendingDelete.title}” by ${
            pendingDelete.artist?.name ?? "Unknown Artist"
          } and its ${pendingDelete.track_count} ${
            pendingDelete.track_count === 1 ? "track" : "tracks"
          } from Trackarr?`}
          confirmLabel={
            pendingDelete.track_count > 0 ? "Delete album and files" : "Delete album"
          }
          onConfirm={confirmDelete}
          onCancel={cancelDelete}
        >
          {pendingDelete.track_count > 0 && (
            <Alert kind="warning">
              <AlertIcon />
              This also permanently deletes the music files of these tracks (
              {pendingDelete.imported_count} imported). It can’t be undone.
            </Alert>
          )}
          {pendingDelete.has_torrent && (
            <p className="muted">
              The saved torrent goes too, so you can’t request more songs from it.
            </p>
          )}
          <p className="muted">Anything in your download client is kept.</p>
        </ConfirmDialog>
      )}

      {openAlbum && (
        <AlbumModal album={openAlbum} onClose={closeAlbum} onChanged={load} />
      )}
    </>
  );
}