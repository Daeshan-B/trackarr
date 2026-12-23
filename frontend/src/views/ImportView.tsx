import { useRef, useState } from "react";
import {
  api,
  type ImportPreviewResult,
  type ImportRunResult,
} from "../api";
import { Alert, PageHeader, Panel } from "../components/ui";
import { ImportIcon } from "../components/Icons";

export default function ImportView({ onImported }: { onImported: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreviewResult | null>(null);
  const [result, setResult] = useState<ImportRunResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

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
        const imported = await api.runImport(file);
        setResult(imported);
        onImported();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Import" />

      <Panel title="Import List">
        <p className="muted">
          Upload a JSON or CSV file. Trackarr autoconverts it to its canonical shape, cleans and
          de-duplicates the rows, sorts them, then resolves each song against MusicBrainz.
        </p>
        <div className="import-controls">
          <input
            ref={inputRef}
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
              {preview.valid} valid · {preview.duplicates} duplicates removed ·{" "}
              {preview.invalid} invalid · {preview.total} total rows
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
        <Alert kind="success">
          Imported {result.added} new · {result.existing} already present · {result.failed}{" "}
          failed.
          {result.errors.length > 0 && (
            <ul className="history-list">
              {result.errors.map((message) => (
                <li key={message}>⚠ {message}</li>
              ))}
            </ul>
          )}
        </Alert>
      )}
    </>
  );
}
