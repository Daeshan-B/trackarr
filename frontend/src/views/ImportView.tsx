import { useState } from "react";
import { api, type ImportPreviewResult, type ImportRunResult } from "../api";
import { errorMessage, plural } from "../messages";
import { Alert, PageHeader, Panel } from "../components/ui";
import { ImportIcon } from "../components/Icons";

export default function ImportView({ onViewLibrary }: { onViewLibrary: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreviewResult | null>(null);
  const [result, setResult] = useState<ImportRunResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function pick(selected: File | null) {
    setFile(selected);
    setPreview(null);
    setResult(null);
    setError(null);
  }

  async function run(kind: "preview" | "import") {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      if (kind === "preview") {
        setPreview(await api.previewImport(file));
      } else {
        setResult(await api.runImport(file));
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  // Rows that could not be read, then songs that could not be found.
  const notAdded = result ? [...result.conversion_errors, ...result.errors] : [];

  return (
    <>
      <PageHeader title="Import" />

      <Panel title="Import List">
        <p className="muted">
          Upload a JSON or CSV file with artists and titles. Trackarr removes duplicates and looks
          each song up on MusicBrainz, which takes a few seconds per song.
        </p>
        <div className="import-controls">
          <input
            type="file"
            accept=".json,.csv,application/json,text/csv"
            onChange={(e) => pick(e.target.files?.[0] ?? null)}
          />
          <button className="btn" disabled={!file || busy} onClick={() => run("preview")}>
            Preview
          </button>
          <button
            className="btn btn-primary"
            disabled={!file || busy}
            onClick={() => run("import")}
          >
            <ImportIcon />
            {busy ? "Working…" : "Import"}
          </button>
        </div>

        <div className="export-links">
          <span className="muted">Export library:</span>
          <a className="btn btn-small" href="/api/v1/export/tracks.json">
            JSON
          </a>
          <a className="btn btn-small" href="/api/v1/export/tracks.csv">
            CSV
          </a>
        </div>
      </Panel>

      {error && <Alert kind="error">{error}</Alert>}

      {preview && (
        <>
          <Panel title="Preview">
            <p className="muted">
              {preview.valid} valid · {preview.duplicates} duplicates removed · {preview.invalid}{" "}
              invalid · {preview.total} total rows
            </p>
            {preview.errors.length > 0 && (
              <ul className="history-list">
                {preview.errors.map((message) => (
                  <li className="muted" key={message}>
                    ⚠ {message}
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          {preview.rows.length > 0 && (
            <Panel flush>
              <table className="table">
                <thead>
                  <tr>
                    <th>Artist</th>
                    <th>Title</th>
                    <th>Album</th>
                    <th>Year</th>
                  </tr>
                </thead>
                <tbody>
                  {preview.rows.map((row, index) => (
                    <tr key={`${row.artist}-${row.title}-${index}`}>
                      <td>{row.artist}</td>
                      <td>{row.title}</td>
                      <td>{row.album ?? "—"}</td>
                      <td>{row.year ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Panel>
          )}
        </>
      )}

      {result && (
        <>
          <Alert kind={notAdded.length > 0 ? "warning" : "success"}>
            <span>
              Added {plural(result.added, "song")} · {result.existing} already in your library ·{" "}
              {notAdded.length} not added
            </span>
            <button type="button" className="btn btn-small" onClick={onViewLibrary}>
              View library
            </button>
          </Alert>
          {notAdded.length > 0 && (
            <Panel title="Not added">
              <ul className="history-list">
                {notAdded.map((message, index) => (
                  <li key={index}>{message}</li>
                ))}
              </ul>
            </Panel>
          )}
        </>
      )}
    </>
  );
}
