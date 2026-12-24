import { useEffect, useState, type FormEvent } from "react";
import {
  api,
  type RecordingDetail,
  type RecordingSearchItem,
  type ReleaseDetail,
  type ReleaseOption,
} from "../api";
import { errorMessage } from "../messages";
import { Alert, Empty, PageHeader, Panel } from "../components/ui";
import { MusicIcon, SearchIcon } from "../components/Icons";

/** A song's length as minutes and seconds. */
function formatLength(ms: number | null): string {
  if (!ms) return "";
  const totalSeconds = Math.round(ms / 1000);
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = String(totalSeconds % 60).padStart(2, "0");
  return `${minutes}:${seconds}`;
}

function coverUrl(mbid: string | null, size: number): string | null {
  if (!mbid) return null;
  const thumb = size > 96 ? 500 : 250;
  return `https://coverartarchive.org/release/${mbid}/front-${thumb}`;
}

function CoverArt({ mbid, size = 56, alt }: { mbid: string | null; size?: number; alt: string }) {
  const [failed, setFailed] = useState(false);
  const url = coverUrl(mbid, size);
  if (!url || failed) {
    const icon = Math.max(16, Math.round(size * 0.4));
    return (
      <span className="cover-placeholder" style={{ width: size, height: size }}>
        <MusicIcon width={icon} height={icon} />
      </span>
    );
  }
  return (
    <img
      className="result-cover"
      style={{ width: size, height: size }}
      src={url}
      alt={alt}
      loading="lazy"
      onError={() => setFailed(true)}
    />
  );
}

/** Searches MusicBrainz and adds the chosen version of a song. */
export default function AddTrackView({ onViewLibrary }: { onViewLibrary: () => void }) {
  const [artist, setArtist] = useState("");
  const [title, setTitle] = useState("");
  const [results, setResults] = useState<RecordingSearchItem[]>([]);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const [details, setDetails] = useState<Record<string, RecordingDetail>>({});
  const [addingKey, setAddingKey] = useState<string | null>(null);
  const [autoSearch, setAutoSearch] = useState(true);
  const [allCountries, setAllCountries] = useState(false);
  const [showAll, setShowAll] = useState<Set<string>>(new Set());
  const [pendingSearch, setPendingSearch] = useState(false);

  useEffect(() => {
    if (notice && !pendingSearch) {
      const timer = window.setTimeout(() => setNotice(null), 6000);
      return () => window.clearTimeout(timer);
    }
  }, [notice, pendingSearch]);

  async function runSearch(countries = allCountries) {
    if (!title.trim()) return;
    setSearching(true);
    setError(null);
    setNotice(null);
    setResults([]);
    setDetails({});
    setOpenId(null);
    try {
      setResults(await api.searchRecordings(artist.trim(), title.trim(), countries));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSearching(false);
    }
  }

  function search(event: FormEvent) {
    event.preventDefault();
    runSearch();
  }

  function toggleCountries() {
    const next = !allCountries;
    setAllCountries(next);
    if (results.length > 0) runSearch(next);
  }

  function toggleShowAll(id: string) {
    setShowAll((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  async function toggle(recording: RecordingSearchItem) {
    if (openId === recording.id) {
      setOpenId(null);
      return;
    }
    setOpenId(recording.id);
    if (details[recording.id]) return;
    // Search results already carry releases, so only fetch full details when the
    // search hit did not include them (saves a MusicBrainz request per expand).
    if (recording.releases && recording.releases.length > 0) return;
    try {
      const detail = await api.recording(recording.id, allCountries);
      setDetails((prev) => ({ ...prev, [recording.id]: detail }));
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function add(recordingId: string, releaseId: string | null) {
    const key = `${recordingId}:${releaseId ?? ""}`;
    setAddingKey(key);
    setError(null);
    setNotice(null);
    try {
      const result = await api.addTrack(recordingId, releaseId);
      const name = result.track.artist?.name ?? "Unknown Artist";
      const addedMessage = result.created
        ? `Added “${result.track.title}” by ${name}.`
        : `“${result.track.title}” is already in the library.`;

      if (!autoSearch || !result.created) {
        setNotice(addedMessage);
        return;
      }

      // Add first (fast), then search and grab the best release. The notice
      // stays visible until the background search finishes.
      setPendingSearch(true);
      setNotice(`${addedMessage} Searching for the best release…`);
      try {
        const outcome = await api.autoSearchTrack(result.track.id);
        setNotice(
          outcome.grabbed && outcome.release
            ? `${addedMessage} Auto-grabbed “${outcome.release.title}”.`
            : `${addedMessage} ${outcome.message}`,
        );
      } catch (err) {
        setNotice(`${addedMessage} Auto-search failed: ${errorMessage(err)}`);
      } finally {
        setPendingSearch(false);
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setAddingKey(null);
    }
  }

  return (
    <>
      <PageHeader title="Add Track" />

      <Panel title="Find a track">
        <form className="form-inline" onSubmit={search}>
          <label className="field">
            <span className="field-label">Artist</span>
            <input
              type="text"
              value={artist}
              onChange={(e) => setArtist(e.target.value)}
              placeholder="Radiohead"
            />
          </label>
          <label className="field">
            <span className="field-label">Title</span>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Karma Police"
              required
            />
          </label>
          <button className="btn btn-primary" type="submit" disabled={searching}>
            <SearchIcon />
            {searching ? "Searching…" : "Search MusicBrainz"}
          </button>
        </form>

        <label className="field-checkbox auto-search-toggle">
          <input
            type="checkbox"
            checked={autoSearch}
            onChange={(e) => setAutoSearch(e.target.checked)}
          />
          <span className="field-label">Auto search &amp; grab the best release after adding</span>
        </label>
        <label className="field-checkbox auto-search-toggle">
          <input type="checkbox" checked={allCountries} onChange={toggleCountries} />
          <span className="field-label">Show releases from all countries</span>
        </label>
        <p className="field-hint">
          By default only your preferred countries are shown. Turn this on for songs that were only
          released elsewhere.
        </p>
      </Panel>

      {error && <Alert kind="error">{error}</Alert>}
      {notice && (
        <Alert kind="success">
          <span>{notice}</span>
          <button className="btn btn-small" onClick={onViewLibrary}>
            View library
          </button>
        </Alert>
      )}

      {results.length > 0 && (
        <div className="results">
          {results.map((recording) => {
            const detail = details[recording.id];
            const releases = detail?.releases ?? recording.releases ?? [];
            const collapsed = !showAll.has(recording.id) && releases.length > 1;
            const visibleReleases = collapsed ? releases.slice(0, 1) : releases;
            const coverMbid = releases[0]?.id ?? null;
            return (
              <Panel key={recording.id} className="result" flush>
                <button className="result-main" type="button" onClick={() => toggle(recording)}>
                  <CoverArt mbid={coverMbid} size={64} alt={recording.title ?? "cover"} />
                  <span className="result-body">
                    <span className="result-title">{recording.title ?? "Untitled"}</span>
                    <span className="result-artist">{recording.artist ?? "Unknown Artist"}</span>
                    {recording.disambiguation && (
                      <span className="result-disambiguation">{recording.disambiguation}</span>
                    )}
                    <span className="result-meta">
                      {releases[0]?.title && `${releases[0].title} · `}
                      {recording.first_release_date ?? "—"}
                      {formatLength(recording.length_ms) &&
                        ` · ${formatLength(recording.length_ms)}`}
                      {recording.isrcs.length > 0 && ` · ISRC ${recording.isrcs[0]}`}
                      {releases.length > 1 && ` · ${releases.length} releases`}
                    </span>
                  </span>
                  {recording.version && <span className="badge">{recording.version}</span>}
                </button>

                {openId === recording.id && (
                  <div className="result-detail">
                    {!detail && releases.length === 0 && <p className="muted">Loading releases…</p>}
                    {detail && releases.length === 0 && (
                      <p className="muted">No releases found for this recording.</p>
                    )}
                    {visibleReleases.map((release) => (
                      <ReleaseRow
                        key={release.id}
                        release={release}
                        recordingId={recording.id}
                        adding={addingKey === `${recording.id}:${release.id}`}
                        onAdd={() => add(recording.id, release.id)}
                      />
                    ))}
                    {releases.length > 1 && (
                      <button
                        type="button"
                        className="btn btn-small show-all-releases"
                        onClick={() => toggleShowAll(recording.id)}
                      >
                        {collapsed ? `Show all ${releases.length} editions` : "Show fewer"}
                      </button>
                    )}
                    <div className="release-card">
                      <span className="cover-placeholder" style={{ width: 56, height: 56 }}>
                        <MusicIcon width={22} height={22} />
                      </span>
                      <div className="release-info">
                        <span className="release-title">Standalone single</span>
                        <span className="release-meta">no album</span>
                      </div>
                      <div className="release-actions">
                        <button
                          className="btn btn-small"
                          type="button"
                          disabled={addingKey === `${recording.id}:`}
                          onClick={() => add(recording.id, null)}
                        >
                          {addingKey === `${recording.id}:` ? "Adding…" : "Add"}
                        </button>
                      </div>
                    </div>
                  </div>
                )}
              </Panel>
            );
          })}
        </div>
      )}

      {!searching && results.length === 0 && !error && !notice && (
        <Panel>
          <Empty>
            <p>Search for a song by artist and title.</p>
            <p>Results come from MusicBrainz.</p>
          </Empty>
        </Panel>
      )}
    </>
  );
}

function ReleaseRow({
  release,
  recordingId,
  adding,
  onAdd,
}: {
  release: ReleaseOption;
  recordingId: string;
  adding: boolean;
  onAdd: () => void;
}) {
  const [detail, setDetail] = useState<ReleaseDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);

  async function toggleDetails() {
    if (open) {
      setOpen(false);
      return;
    }
    setOpen(true);
    if (detail || loading) return;
    setLoading(true);
    setError(null);
    try {
      setDetail(await api.release(release.id));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="release-card">
      <CoverArt mbid={release.id} size={56} alt={release.title ?? "cover"} />
      <div className="release-info">
        <span className="release-title">{release.title ?? "Untitled"}</span>
        <span className="release-meta">
          {release.date ?? "—"}
          {release.country ? ` · ${release.country}` : ""}
          {release.format ? ` · ${release.format}` : ""}
          {release.track_number ? ` · track ${release.track_number}` : ""}
          {release.album_type ? ` · ${release.album_type}` : ""}
          {release.track_count ? ` · ${release.track_count} tracks` : ""}
        </span>
        {open && (
          <div className="release-extra">
            {loading && <span className="muted">Loading details…</span>}
            {error && <span className="alert alert-error">{error}</span>}
            {detail && <ReleaseDetails detail={detail} recordingId={recordingId} />}
          </div>
        )}
      </div>
      <div className="release-actions">
        <button className="btn btn-small" type="button" onClick={toggleDetails}>
          {open ? "Less" : "Details"}
        </button>
        <button className="btn btn-small" type="button" disabled={adding} onClick={onAdd}>
          {adding ? "Adding…" : "Add"}
        </button>
      </div>
    </div>
  );
}

function ReleaseDetails({ detail, recordingId }: { detail: ReleaseDetail; recordingId: string }) {
  const facts: Array<[string, string | null | undefined]> = [
    ["Date", detail.date],
    ["Country", detail.country],
    ["Status", detail.status],
    ["Format", detail.format],
    ["Label", detail.label],
    ["Catalog", detail.catalog_number],
    ["Barcode", detail.barcode],
    ["Type", detail.album_type],
    ["Note", detail.disambiguation],
  ];

  return (
    <div className="release-detail-grid">
      <div className="release-facts">
        {facts
          .filter(([, value]) => value)
          .map(([label, value]) => (
            <div className="fact" key={label}>
              <span className="fact-label">{label}</span>
              <span>{value}</span>
            </div>
          ))}
      </div>
      {detail.media.length > 0 && (
        <div className="release-tracklist">
          {detail.media.map((medium) => (
            <div className="medium" key={medium.position ?? 0}>
              {detail.media.length > 1 && (
                <div className="medium-head">
                  Disc {medium.position}
                  {medium.format ? ` · ${medium.format}` : ""}
                </div>
              )}
              <ol>
                {medium.tracks.map((track) => (
                  <li
                    key={`${medium.position}-${track.position}`}
                    className={track.recording_id === recordingId ? "is-recording" : ""}
                  >
                    <span className="track-pos">{track.position}</span>
                    <span className="track-title">{track.title}</span>
                    <span className="track-len">{formatLength(track.length_ms)}</span>
                  </li>
                ))}
              </ol>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
