import { useCallback, useEffect, useState } from "react";
import { api, type Artist } from "../api";
import { errorMessage } from "../messages";
import { Alert, Empty, PageHeader, Panel } from "../components/ui";

export default function ArtistsView() {
  const [artists, setArtists] = useState<Artist[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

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
                <th>MusicBrainz</th>
              </tr>
            </thead>
            <tbody>
              {artists.map((artist) => (
                <tr key={artist.id}>
                  <td>{artist.name}</td>
                  <td>{artist.mbid ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      )}
    </>
  );
}
