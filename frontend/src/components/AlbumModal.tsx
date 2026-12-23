import { useCallback, useEffect, useState } from "react";
import { api, type AlbumDetail, type AlbumSummary, type AlbumTorrent } from "../api";
import { useCan } from "../auth";
import { formatSize } from "../format";
import { Alert } from "./ui";

const SONG_BADGE = { requested: "badge-info", imported: "badge-imported" };

function position(disc: number | null, track: number | null): string {
  if (track === null) return "—";
  return disc ? `${disc}-${String(track).padStart(2, "0")}` : String(track);
}

export default function AlbumModal({
  album,
  onClose,
  onChanged,
}: {
  album: AlbumSummary;
  onClose: () => void;
  onChanged: () => void;
}) {
  const canRequest = useCan("request");
  const [detail, setDetail] = useState<AlbumDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setDetail(await api.album(album.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, [album.id]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    document.addEventListener("keydown", onKey);
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = previous;
    };
  }, [onClose]);

  async function requestSongs(torrent: AlbumTorrent, files: string[], key: string) {
    setBusy(key);
    setError(null);
    setNotice(null);
    try {
      const { requested } = await api.requestSongs(torrent.id, files);
      setNotice(
        `Requested ${requested} ${requested === 1 ? "song" : "songs"}. Follow progress in Downloads.`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      await load();
      onChanged();
      setBusy(null);
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div
        className="modal album-modal"
        role="dialog"
        aria-modal="true"
        aria-label={album.title}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-header">
          <div>
            <h2>{album.title}</h2>
            <p className="muted modal-subtitle">
              {[album.artist?.name, album.year, album.album_type].filter(Boolean).join(" · ")}
            </p>
          </div>
          <button type="button" className="modal-close" onClick={onClose} aria-label="Close">
            ×
          </button>
        </header>

        <div className="modal-body">
          {error && <Alert kind="error">{error}</Alert>}
          {notice && <Alert kind="success">{notice}</Alert>}
          {!detail && !error && <p className="muted">Loading songs…</p>}

          {detail?.saved_torrents.map((torrent) => {
            const available = torrent.songs.filter((song) => song.status === "available");
            return (
              <section className="album-torrent" key={torrent.id}>
                <div className="search-toolbar">
                  <span className="muted album-torrent-title" title={torrent.title}>
                    {torrent.title}
                  </span>
                  <button
                    type="button"
                    className="btn btn-small"
                    disabled={busy !== null || available.length === 0 || !canRequest}
                    onClick={() =>
                      requestSongs(
                        torrent,
                        available.map((song) => song.file),
                        `all-${torrent.id}`,
                      )
                    }
                  >
                    {busy === `all-${torrent.id}`
                      ? "Requesting…"
                      : `Request all (${available.length})`}
                  </button>
                </div>
                <div className="release-table-wrap">
                  <table className="release-table">
                    <thead>
                      <tr>
                        <th>#</th>
                        <th>Title</th>
                        <th>Size</th>
                        <th />
                      </tr>
                    </thead>
                    <tbody>
                      {torrent.songs.map((song) => (
                        <tr key={song.file}>
                          <td className="muted nowrap">
                            {position(song.disc_number, song.track_number)}
                          </td>
                          <td className="album-song-title" title={song.file}>
                            {song.title}
                          </td>
                          <td className="nowrap">{formatSize(song.size)}</td>
                          <td className="album-song-action">
                            {song.status === "available" ? (
                              <button
                                type="button"
                                className="btn btn-small"
                                disabled={busy !== null || !canRequest}
                                aria-label={`Request ${song.title}`}
                                onClick={() => requestSongs(torrent, [song.file], song.file)}
                              >
                                {busy === song.file ? "Requesting…" : "Request"}
                              </button>
                            ) : (
                              <span className={`badge ${SONG_BADGE[song.status]}`}>
                                {song.status}
                              </span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            );
          })}

          {detail && detail.saved_torrents.length === 0 && (
            <>
              {detail.tracks.length > 0 && (
                <div className="album-tracks">
                  <ul>
                    {detail.tracks.map((track) => (
                      <li key={track.id}>
                        <span className="track-pos">{track.track_number ?? "—"}</span>
                        <span className="track-title">{track.title}</span>
                        <span className={`badge badge-${track.status}`}>{track.status}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              <p className="muted">
                Once you grab a torrent of this album, all of its songs are listed here to
                request.
              </p>
            </>
          )}
        </div>

        <footer className="modal-footer">
          <button type="button" className="btn" onClick={onClose}>
            Close
          </button>
        </footer>
      </div>
    </div>
  );
}
