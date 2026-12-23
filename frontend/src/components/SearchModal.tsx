import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type Release, type Track } from "../api";
import { formatSize } from "../format";
import { Alert } from "./ui";
import SortHeader, { type SortDir } from "./SortHeader";

type SortKey = "title" | "indexer" | "quality" | "seeders" | "leechers" | "size" | "age";

const TEXT_SORTS: SortKey[] = ["title", "indexer", "quality"];

function formatAge(value: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  const days = Math.floor((Date.now() - date.getTime()) / 86_400_000);
  if (days <= 0) return "today";
  if (days === 1) return "1 day";
  if (days < 30) return `${days} days`;
  if (days < 365) {
    const months = Math.floor(days / 30);
    return months === 1 ? "1 month" : `${months} months`;
  }
  const years = Math.floor(days / 365);
  return years === 1 ? "1 year" : `${years} years`;
}

function sortValue(release: Release, key: SortKey): string | number {
  switch (key) {
    case "title":
      return release.title.toLowerCase();
    case "indexer":
      return (release.indexer?.name ?? "").toLowerCase();
    case "quality":
      return (release.quality ?? "").toLowerCase();
    case "seeders":
      return release.seeders ?? -1;
    case "leechers":
      return release.leechers ?? -1;
    case "size":
      return release.size ?? -1;
    case "age":
      return release.published_at ? Date.parse(release.published_at) || 0 : 0;
    default:
      return "";
  }
}

export default function SearchModal({ track, onClose }: { track: Track; onClose: () => void }) {
  const [releases, setReleases] = useState<Release[]>([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [sortKey, setSortKey] = useState<SortKey>("seeders");
  const [sortDir, setSortDir] = useState<SortDir>("desc");
  const [grabbingId, setGrabbingId] = useState<number | null>(null);
  const [autoSearching, setAutoSearching] = useState(false);
  const [noticeKind, setNoticeKind] = useState<"success" | "info">("success");

  const runSearch = useCallback(async () => {
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const response = await api.searchTrack(track.id);
      setReleases(response.releases);
      setSearched(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [track.id]);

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

  function changeSort(key: SortKey) {
    if (key === sortKey) {
      setSortDir((prev) => (prev === "asc" ? "desc" : "asc"));
      return;
    }
    setSortKey(key);
    setSortDir(TEXT_SORTS.includes(key) ? "asc" : "desc");
  }

  const sorted = useMemo(() => {
    const result = [...releases];
    result.sort((a, b) => {
      const left = sortValue(a, sortKey);
      const right = sortValue(b, sortKey);
      const comparison =
        typeof left === "number" && typeof right === "number"
          ? left - right
          : String(left).localeCompare(String(right));
      return sortDir === "asc" ? comparison : -comparison;
    });
    return result;
  }, [releases, sortKey, sortDir]);

  async function grab(release: Release) {
    setGrabbingId(release.id);
    setNotice(null);
    setNoticeKind("success");
    try {
      const result = await api.grabTrack(track.id, release.id);
      setNotice(result.message);
      setReleases((prev) =>
        prev.map((item) => (item.id === release.id ? { ...item, grabbed: true } : item)),
      );
    } catch (err) {
      setNotice(err instanceof Error ? err.message : String(err));
    } finally {
      setGrabbingId(null);
    }
  }

  async function autoSearch() {
    setAutoSearching(true);
    setError(null);
    setNotice(null);
    setNoticeKind("success");
    try {
      const outcome = await api.autoSearchTrack(track.id);
      setSearched(true);
      setNotice(outcome.message);
      setNoticeKind(outcome.grabbed ? "success" : "info");
      if (outcome.release) {
        const grabbedRelease = outcome.release;
        setReleases((prev) => {
          const exists = prev.some((item) => item.id === grabbedRelease.id);
          if (exists) {
            return prev.map((item) =>
              item.id === grabbedRelease.id
                ? { ...item, grabbed: true }
                : item,
            );
          }
          return [{ ...grabbedRelease, grabbed: true }, ...prev];
        });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setAutoSearching(false);
    }
  }

  const artist = track.artist?.name ?? "";
  const album = track.album?.title ?? "";
  const albumSearch = Boolean(album) && album.toLowerCase() !== track.title.toLowerCase();

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div
        className="modal search-modal"
        role="dialog"
        aria-modal="true"
        aria-label={`Search releases for ${track.title}`}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-header">
          <div>
            <h2>{track.title}</h2>
            <p className="muted modal-subtitle">
              <span>
                {artist}
                {artist ? " · " : ""}
                {album || "Single"}
              </span>
              {albumSearch && <span className="badge badge-info">album search</span>}
            </p>
          </div>
          <button type="button" className="modal-close" onClick={onClose} aria-label="Close">
            ×
          </button>
        </header>

        <div className="modal-body">
          <div className="search-toolbar">
            <div className="search-count">
              {loading ? (
                <span className="muted">Searching indexers…</span>
              ) : searched ? (
                <>
                  <strong>{sorted.length}</strong> releases
                </>
              ) : (
                <span className="muted">Choose a search mode</span>
              )}
            </div>
            <div className="search-controls">
              <button
                type="button"
                className="btn btn-small"
                onClick={runSearch}
                disabled={loading || autoSearching}
              >
                {loading ? "Searching…" : "Interactive search"}
              </button>
              <button
                type="button"
                className="btn btn-small btn-primary"
                onClick={autoSearch}
                disabled={autoSearching || loading}
              >
                {autoSearching ? "Auto-searching…" : "Auto search"}
              </button>
            </div>
          </div>

          {error && <Alert kind="error">{error}</Alert>}
          {notice && <Alert kind={noticeKind}>{notice}</Alert>}

          {!loading && !searched && !error && (
            <div className="empty">
              <p>Choose a search mode.</p>
              <p className="muted">
                Interactive search lists every release so you can pick one. Auto
                search grabs the best match immediately.
              </p>
            </div>
          )}

          {!loading && searched && releases.length === 0 && !error && (
            <div className="empty">
              <p>No releases found for this album or track.</p>
              <p className="muted">
                Your allowed audio qualities may be hiding results (Settings →
                Profiles), or some indexers may be unavailable (Settings → Indexers).
              </p>
            </div>
          )}

          {sorted.length > 0 && (
            <div className="release-table-wrap">
              <table className="release-table">
                <thead>
                  <tr>
                    <SortHeader
                      label="Release"
                      sortKey="title"
                      active={sortKey === "title"}
                      dir={sortDir}
                      onSort={changeSort}
                    />
                    <SortHeader
                      label="Indexer"
                      sortKey="indexer"
                      active={sortKey === "indexer"}
                      dir={sortDir}
                      onSort={changeSort}
                    />
                    <SortHeader
                      label="Format"
                      sortKey="quality"
                      active={sortKey === "quality"}
                      dir={sortDir}
                      onSort={changeSort}
                    />
                    <SortHeader
                      label="Seeds"
                      sortKey="seeders"
                      active={sortKey === "seeders"}
                      dir={sortDir}
                      onSort={changeSort}
                    />
                    <SortHeader
                      label="Leech"
                      sortKey="leechers"
                      active={sortKey === "leechers"}
                      dir={sortDir}
                      onSort={changeSort}
                    />
                    <SortHeader
                      label="Size"
                      sortKey="size"
                      active={sortKey === "size"}
                      dir={sortDir}
                      onSort={changeSort}
                    />
                    <SortHeader
                      label="Age"
                      sortKey="age"
                      active={sortKey === "age"}
                      dir={sortDir}
                      onSort={changeSort}
                    />
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {sorted.map((release) => (
                    <tr key={release.id} className={release.grabbed ? "is-grabbed" : ""}>
                      <td className="release-title-cell" title={release.title}>
                        {release.title}
                      </td>
                      <td className="muted">{release.indexer?.name ?? "—"}</td>
                      <td>
                        {release.quality ? (
                          <span className="badge badge-info">{release.quality}</span>
                        ) : (
                          <span className="muted">—</span>
                        )}
                      </td>
                      <td className="numeric">{release.seeders ?? 0}</td>
                      <td className="numeric">{release.leechers ?? 0}</td>
                      <td className="numeric">{formatSize(release.size)}</td>
                      <td className="numeric">{formatAge(release.published_at)}</td>
                      <td className="row-actions">
                        <button
                          type="button"
                          className="btn btn-small"
                          disabled={release.grabbed || grabbingId === release.id}
                          onClick={() => grab(release)}
                        >
                          {release.grabbed
                            ? "Grabbed"
                            : grabbingId === release.id
                              ? "Grabbing…"
                              : "Grab"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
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