import { useEffect, useState, type FormEvent } from "react";
import { api, type QualityOptions, type RootFolder, type Settings, type User } from "../api";
import { formatSize } from "../format";
import { errorMessage } from "../messages";
import { useUser } from "../auth";
import DatabasePanel from "../components/DatabasePanel";
import MaintenancePanel from "../components/MaintenancePanel";
import QualityPicker from "../components/QualityPicker";
import UsersPanel from "../components/UsersPanel";
import { LANGUAGE_OPTIONS } from "../languages";
import { Alert, PageHeader, Panel } from "../components/ui";
import ClientsView from "./ClientsView";
import IndexersView from "./IndexersView";

type SettingsTab =
  "profile" | "media" | "indexers" | "clients" | "maintenance" | "users" | "database";

const TABS: Array<{ key: SettingsTab; label: string; admin?: boolean }> = [
  { key: "profile", label: "Profiles" },
  { key: "media", label: "Media Management" },
  { key: "indexers", label: "Indexers" },
  { key: "clients", label: "Download Clients" },
  { key: "maintenance", label: "Maintenance" },
  { key: "users", label: "Users", admin: true },
  { key: "database", label: "Database", admin: true },
];

function previewNaming(format: string): string {
  const sample: Record<string, string> = {
    artist: "Radiohead",
    album: "OK Computer",
    year: "1997",
    track: "06",
    title: "Karma Police",
    ext: ".flac",
  };
  return Object.entries(sample).reduce(
    (text, [key, value]) => text.replaceAll(`{${key}}`, value),
    format,
  );
}

export default function SettingsView({ onUserChanged }: { onUserChanged: (user: User) => void }) {
  const user = useUser();
  const [tab, setTab] = useState<SettingsTab>("profile");
  const [form, setForm] = useState<Settings | null>(null);
  const [qualities, setQualities] = useState<QualityOptions | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [root, setRoot] = useState<RootFolder | null>(null);

  useEffect(() => {
    Promise.all([api.settings(), api.qualities()])
      .then(([settings, options]) => {
        setForm(settings);
        setQualities(options);
      })
      .catch((err) => setError(errorMessage(err)));
    api
      .rootFolder()
      .then(setRoot)
      .catch(() => undefined);
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    setError(null);
    setNotice(null);
    try {
      setForm(await api.updateSettings(form));
      setRoot(await api.rootFolder().catch(() => null));
      setNotice("Settings saved.");
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  function set<K extends keyof Settings>(key: K, value: Settings[K]) {
    setForm((prev) => prev && { ...prev, [key]: value });
  }

  return (
    <>
      <PageHeader title="Settings" />

      <div className="settings-layout">
        <nav className="settings-nav">
          {TABS.filter((item) => !item.admin || user.is_admin).map((item) => (
            <button
              key={item.key}
              type="button"
              className={tab === item.key ? "settings-nav-link active" : "settings-nav-link"}
              onClick={() => setTab(item.key)}
            >
              {item.label}
            </button>
          ))}
        </nav>

        <div className="settings-content">
          {tab === "indexers" && <IndexersView />}
          {tab === "clients" && <ClientsView />}
          {tab === "maintenance" && <MaintenancePanel />}
          {tab === "users" && user.is_admin && <UsersPanel onSelfChanged={onUserChanged} />}
          {tab === "database" && user.is_admin && <DatabasePanel />}

          {(tab === "profile" || tab === "media") && !form && (
            <Panel>{error ? `Could not load your settings: ${error}` : "Loading…"}</Panel>
          )}
          {(tab === "profile" || tab === "media") && form && (
            <form onSubmit={submit}>
              {tab === "profile" && qualities && (
                <QualityPicker
                  options={qualities}
                  value={form.allowed_qualities}
                  onChange={(value) => set("allowed_qualities", value)}
                />
              )}

              {tab === "profile" && (
                <Panel title="Search and grabbing">
                  <div className="form-grid">
                    <label className="field field-wide">
                      <span className="field-label">Categories</span>
                      <input
                        type="text"
                        value={form.categories}
                        onChange={(e) => set("categories", e.target.value)}
                      />
                      <span className="field-hint">
                        Torznab category IDs used for every indexer. Audio: 3000, 3010 (MP3), 3020
                        (Video), 3030 (Audiobook), 3040 (Lossless), 3050 (Other).
                      </span>
                    </label>

                    <label className="field">
                      <span className="field-label">Preferred format</span>
                      <select
                        value={form.preferred_format}
                        onChange={(e) => set("preferred_format", e.target.value)}
                      >
                        <option value="FLAC">FLAC</option>
                        <option value="MP3">MP3</option>
                        <option value="any">Any</option>
                      </select>
                    </label>

                    <label className="field">
                      <span className="field-label">Preferred language</span>
                      <select
                        value={form.preferred_language}
                        onChange={(e) => set("preferred_language", e.target.value)}
                      >
                        {LANGUAGE_OPTIONS.map((option) => (
                          <option key={option.value} value={option.value}>
                            {option.label}
                          </option>
                        ))}
                      </select>
                    </label>

                    <label className="field">
                      <span className="field-label">Preferred countries</span>
                      <input
                        type="text"
                        value={form.preferred_countries}
                        onChange={(e) => set("preferred_countries", e.target.value)}
                      />
                      <span className="field-hint">
                        Comma-separated country codes, e.g. US,CA,GB. Releases from other countries
                        are hidden in search results.
                      </span>
                    </label>

                    <label className="field">
                      <span className="field-label">Minimum seeders</span>
                      <input
                        type="number"
                        min={0}
                        value={form.min_seeders}
                        onChange={(e) => set("min_seeders", Number(e.target.value))}
                      />
                    </label>

                    <label className="field">
                      <span className="field-label">Replace stuck downloads after (hours)</span>
                      <input
                        type="number"
                        min={0}
                        value={form.stalled_timeout_hours}
                        onChange={(e) => set("stalled_timeout_hours", Number(e.target.value))}
                      />
                    </label>

                    <label className="field">
                      <span className="field-label">Stop seeding after ratio</span>
                      <input
                        type="number"
                        min={0}
                        step={0.1}
                        value={form.seed_ratio}
                        onChange={(e) => set("seed_ratio", Number(e.target.value))}
                      />
                      <span className="field-hint">0 keeps seeding forever.</span>
                    </label>

                    <label className="field-checkbox">
                      <input
                        type="checkbox"
                        checked={form.auto_grab}
                        onChange={(e) => set("auto_grab", e.target.checked)}
                      />
                      <span className="field-label">Auto grab</span>
                    </label>

                    <label className="field-checkbox">
                      <input
                        type="checkbox"
                        checked={form.upgrade_quality}
                        onChange={(e) => set("upgrade_quality", e.target.checked)}
                      />
                      <span className="field-label">Upgrade quality</span>
                    </label>

                    <p className="field-hint field-wide">
                      Preferred format and language guide automatic grabbing. They never hide search
                      results. A stuck download is only dropped once another release is found; 0
                      hours turns that off. Upgrade quality also grabs a better format for songs you
                      already have.
                    </p>
                  </div>
                </Panel>
              )}

              {tab === "media" && (
                <>
                  <Panel title="Root folder">
                    <div className="form-grid">
                      <label className="field field-wide">
                        <span className="field-label">Music folder</span>
                        <input
                          type="text"
                          value={form.library_dir}
                          onChange={(e) => set("library_dir", e.target.value)}
                          placeholder="/music"
                        />
                        <span className="field-hint">
                          Where Trackarr stores your music. One folder for everything — every song
                          is filed under it.
                        </span>
                      </label>
                      <label className="field-checkbox">
                        <input
                          type="checkbox"
                          checked={form.create_folders}
                          onChange={(e) => set("create_folders", e.target.checked)}
                        />
                        <span className="field-label">Create folders</span>
                      </label>
                      <p className="field-hint field-wide">
                        Create the artist and album folders as soon as a song is added, so your
                        library stays organized even before it downloads.
                      </p>
                      <label className="field field-wide">
                        <span className="field-label">Recycle bin (optional)</span>
                        <input
                          type="text"
                          value={form.recycle_bin}
                          onChange={(e) => set("recycle_bin", e.target.value)}
                          placeholder="/config/recycle-bin"
                        />
                        <span className="field-hint">
                          Deleted songs are moved here instead of being erased. Leave empty to
                          delete them for good.
                        </span>
                      </label>
                      <label className="field">
                        <span className="field-label">Purge recycle bin after (days)</span>
                        <input
                          type="number"
                          min={0}
                          value={form.recycle_bin_days}
                          onChange={(e) => set("recycle_bin_days", Number(e.target.value))}
                        />
                        <span className="field-hint">0 keeps files forever.</span>
                      </label>
                      {root && (
                        <p className="field-hint field-wide">
                          {root.free !== null && root.total !== null
                            ? `${formatSize(root.free)} free of ${formatSize(root.total)}`
                            : "Free space is not available for this folder."}
                        </p>
                      )}
                    </div>
                  </Panel>

                  <Panel title="Naming">
                    <div className="form-grid">
                      <label className="field field-wide">
                        <span className="field-label">Naming format</span>
                        <input
                          type="text"
                          value={form.naming_format}
                          onChange={(e) => set("naming_format", e.target.value)}
                        />
                        <span className="field-hint">
                          Placeholders: {"{artist}"} {"{album}"} {"{year}"} {"{track}"} {"{title}"}{" "}
                          {"{ext}"}
                        </span>
                      </label>
                      <p className="field-hint field-wide">
                        Preview:{" "}
                        <code>
                          {form.library_dir.replace(/\/$/, "")}/{previewNaming(form.naming_format)}
                        </code>
                      </p>
                    </div>
                  </Panel>

                  <Panel title="Import">
                    <div className="form-grid">
                      <label className="field">
                        <span className="field-label">Import mode</span>
                        <select
                          value={form.import_mode}
                          onChange={(e) => set("import_mode", e.target.value)}
                        >
                          <option value="copy">Copy</option>
                          <option value="move">Move</option>
                          <option value="hardlink">Hard link</option>
                        </select>
                        <span className="field-hint">
                          A hard link takes no extra space, but the song keeps its original tags so
                          it can still be seeded.
                        </span>
                      </label>
                      <label className="field-checkbox">
                        <input
                          type="checkbox"
                          checked={form.auto_import}
                          onChange={(e) => set("auto_import", e.target.checked)}
                        />
                        <span className="field-label">Auto import</span>
                      </label>
                    </div>
                  </Panel>

                  <Panel title="Scheduling">
                    <div className="form-grid">
                      <label className="field">
                        <span className="field-label">RSS sync (minutes)</span>
                        <input
                          type="number"
                          min={1}
                          value={form.rss_sync_interval_minutes}
                          onChange={(e) => set("rss_sync_interval_minutes", Number(e.target.value))}
                        />
                      </label>
                      <label className="field">
                        <span className="field-label">Wanted search (hours)</span>
                        <input
                          type="number"
                          min={1}
                          value={form.wanted_search_interval_hours}
                          onChange={(e) =>
                            set("wanted_search_interval_hours", Number(e.target.value))
                          }
                        />
                      </label>
                      <label className="field">
                        <span className="field-label">Import scan (seconds)</span>
                        <input
                          type="number"
                          min={10}
                          value={form.import_scan_interval_seconds}
                          onChange={(e) =>
                            set("import_scan_interval_seconds", Number(e.target.value))
                          }
                        />
                      </label>
                    </div>
                  </Panel>
                </>
              )}

              <div className="form-actions">
                <button className="btn btn-primary" type="submit">
                  Save settings
                </button>
              </div>

              {error && <Alert kind="error">{error}</Alert>}
              {notice && <Alert kind="success">{notice}</Alert>}
            </form>
          )}
        </div>
      </div>
    </>
  );
}
