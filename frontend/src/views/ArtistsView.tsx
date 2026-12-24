import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type Artist } from "../api";
import { useCan } from "../auth";
import { errorMessage } from "../messages";
import { Alert, Empty, PageHeader, Panel } from "../components/ui";

export default function ArtistsView() {
  const canSettings = useCan("settings");
  const [artists, setArtists] = useState<Artist[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<Artist | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setArtists(await api.artists());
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

  return (
    <>
      <PageHeader title="Artists" actions={<span className="page-count">{artists.length}</span>} />

      {error && <Alert kind="error">{error}</Alert>}
      {loading && <Panel>Loading…</Panel>}

      {!loading && artists.length === 0 && (
        <Panel>
          <Empty>No artists yet. Add a track to create one.</Empty>
        </Panel>
      )}

      {!loading && artists.length > 0 && (
        <Panel flush>
          <table className="table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Root folder</th>
                <th>MusicBrainz</th>
                {canSettings && <th />}
              </tr>
            </thead>
            <tbody>
              {artists.map((artist) => (
                <tr key={artist.id}>
                  <td>{artist.name}</td>
                  <td className="muted">{artist.root_folder ?? "Default"}</td>
                  <td>{artist.mbid ?? "—"}</td>
                  {canSettings && (
                    <td className="row-actions">
                      <button className="btn btn-small" onClick={() => setEditing(artist)}>
                        Edit
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      )}

      {editing && (
        <ArtistRootModal artist={editing} onClose={() => setEditing(null)} onSaved={load} />
      )}
    </>
  );
}

function ArtistRootModal({
  artist,
  onClose,
  onSaved,
}: {
  artist: Artist;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [root, setRoot] = useState(artist.root_folder ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await api.updateArtist(artist.id, root.trim() || null);
      onSaved();
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <form
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-label={`Root folder for ${artist.name}`}
        onClick={(event) => event.stopPropagation()}
        onSubmit={save}
      >
        <header className="modal-header">
          <h2>{artist.name}</h2>
          <button type="button" className="modal-close" onClick={onClose} aria-label="Close">
            ×
          </button>
        </header>
        <div className="modal-body">
          {error && <Alert kind="error">{error}</Alert>}
          <label className="field">
            <span className="field-label">Root folder</span>
            <input
              type="text"
              value={root}
              onChange={(event) => setRoot(event.target.value)}
              placeholder="Default"
            />
            <span className="field-hint">
              Leave empty to use the default folder from Media Management.
            </span>
          </label>
        </div>
        <footer className="modal-footer">
          <button type="button" className="btn" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={saving}>
            {saving ? "Saving…" : "Save"}
          </button>
        </footer>
      </form>
    </div>
  );
}
