import { useCallback, useState } from "react";
import { api, type EmptyItems } from "../api";
import { errorMessage, plural } from "../messages";
import { useCan } from "../auth";
import ConfirmDialog from "./ConfirmDialog";
import { Alert, Panel } from "./ui";

function summary(items: EmptyItems): string {
  return [
    plural(items.tracks.length, "track"),
    plural(items.albums.length, "album"),
    plural(items.artists.length, "artist"),
  ].join(", ");
}

function ItemList({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div className="empty-items">
      <strong>{title}</strong>
      <ul>
        {items.map((item, index) => (
          <li key={index}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

/** Clean-up tools on the Settings page. */
export default function MaintenancePanel() {
  const canDelete = useCan("delete");
  const [busy, setBusy] = useState<"refresh" | "empty" | "move" | null>(null);
  const [preview, setPreview] = useState<EmptyItems | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const closePreview = useCallback(() => setPreview(null), []);

  async function run(action: "refresh" | "empty" | "move", task: () => Promise<void>) {
    setBusy(action);
    setNotice(null);
    setError(null);
    try {
      await task();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  const moveFiles = () =>
    run("move", async () => {
      const result = await api.moveFiles();
      setNotice(`Moved ${plural(result.moved, "song")}.`);
      if (result.errors.length > 0) {
        setError(`${plural(result.errors.length, "problem")}: ${result.errors.join("; ")}`);
      }
    });

  const refresh = () =>
    run("refresh", async () => {
      const result = await api.refreshMetadata();
      const notFound = result.not_found ? ` ${result.not_found} not found on MusicBrainz.` : "";
      const merged = result.merged
        ? ` Moved ${plural(result.merged, "song")} into the right album.`
        : "";
      setNotice(`Refreshed ${plural(result.albums, "album")}.${merged}${notFound}`);
      if (result.errors.length > 0) {
        setError(`${plural(result.errors.length, "problem")}: ${result.errors.join("; ")}`);
      }
    });

  const findEmpty = () =>
    run("empty", async () => {
      const found = await api.previewEmpty();
      if (found.tracks.length + found.albums.length + found.artists.length === 0) {
        setNotice(
          found.downloading > 0
            ? `Nothing to remove. ${plural(found.downloading, "track")} still downloading.`
            : "Nothing to remove.",
        );
        return;
      }
      setPreview(found);
    });

  const removeEmpty = () => {
    setPreview(null);
    run("empty", async () => {
      setNotice(`Removed ${summary(await api.removeEmpty())}.`);
    });
  };

  return (
    <Panel title="Maintenance">
      {error && <Alert kind="error">{error}</Alert>}
      {notice && <Alert kind="success">{notice}</Alert>}

      <div className="maintenance-row">
        <div>
          <strong>Clean metadata</strong>
          <p className="muted">
            Update album titles, types, years and covers from MusicBrainz, and move songs filed
            under a single into the album they came from. Takes a second or more per album.
          </p>
        </div>
        <button type="button" className="btn" disabled={busy !== null} onClick={refresh}>
          {busy === "refresh" ? "Cleaning…" : "Clean metadata"}
        </button>
      </div>

      <div className="maintenance-row">
        <div>
          <strong>Move files</strong>
          <p className="muted">
            Move imported songs to where their current root folder says they belong. Run this after
            changing the root folder.
          </p>
        </div>
        <button type="button" className="btn" disabled={busy !== null} onClick={moveFiles}>
          {busy === "move" ? "Moving…" : "Move files"}
        </button>
      </div>

      <div className="maintenance-row">
        <div>
          <strong>Remove empty</strong>
          <p className="muted">
            Remove tracks that never downloaded, and albums and artists left with nothing. You can
            review the list first.
          </p>
        </div>
        <button
          type="button"
          className="btn"
          disabled={busy !== null || !canDelete}
          onClick={findEmpty}
        >
          {busy === "empty" ? "Working…" : "Remove empty…"}
        </button>
      </div>

      {preview && (
        <ConfirmDialog
          title="Remove empty"
          message={`This removes ${summary(preview)} from Trackarr, including wanted tracks. No music files are deleted.${
            preview.downloading > 0
              ? ` ${plural(preview.downloading, "track")} still downloading will be kept.`
              : ""
          }`}
          confirmLabel="Remove"
          onConfirm={removeEmpty}
          onCancel={closePreview}
        >
          <ItemList title="Tracks" items={preview.tracks} />
          <ItemList title="Albums" items={preview.albums} />
          <ItemList title="Artists" items={preview.artists} />
        </ConfirmDialog>
      )}
    </Panel>
  );
}
