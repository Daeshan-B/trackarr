import { useEffect, useState, type FormEvent } from "react";
import { api, type QualityOptions, type Settings, type User } from "../api";
import { useUser } from "../auth";
import DatabasePanel from "../components/DatabasePanel";
import MaintenancePanel from "../components/MaintenancePanel";
import QualityPicker from "../components/QualityPicker";
import UsersPanel from "../components/UsersPanel";
import { LANGUAGE_OPTIONS } from "../filters";
import { Alert, PageHeader, Panel } from "../components/ui";
import ClientsView from "./ClientsView";
import IndexersView from "./IndexersView";

type SettingsTab =
  | "profile"
  | "library"
  | "indexers"
  | "clients"
  | "maintenance"
  | "users"
  | "database";

const TABS: Array<{ key: SettingsTab; label: string; admin?: boolean }> = [
  { key: "profile", label: "Profiles" },
  { key: "library", label: "Library" },
  { key: "indexers", label: "Indexers" },
  { key: "clients", label: "Download Clients" },
  { key: "maintenance", label: "Maintenance" },
  { key: "users", label: "Users", admin: true },
  { key: "database", label: "Database", admin: true },
];

const EMPTY: Settings = {
  import_mode: "copy",
  auto_import: true,
  auto_grab: false,
  categories: "3000,3010,3030,3040",
  allowed_qualities: "any",
  min_seeders: 1,
  stalled_timeout_hours: 6,
  preferred_format: "FLAC",
  preferred_language: "en",
  naming_format: "{artist}/{album} ({year})/{track} - {title}{ext}",
  rss_sync_interval_minutes: 15,
  wanted_search_interval_hours: 24,
  import_scan_interval_seconds: 60,
};

export default function SettingsView({
  onUserChanged,
}: {
  onUserChanged: (user: User) => void;
}) {
  const user = useUser();
  const [tab, setTab] = useState<SettingsTab>("profile");
  const [form, setForm] = useState<Settings>({ ...EMPTY });
  const [qualities, setQualities] = useState<QualityOptions | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.settings(), api.qualities()])
      .then(([settings, options]) => {
        setForm(settings);
        setQualities(options);
      })
      .catch((err) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoading(false));
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await api.updateSettings(form);
      setNotice("Settings saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  function set<K extends keyof Settings>(key: K, value: Settings[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  if (loading) {
    return <Panel>Loading…</Panel>;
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
              className={
                tab === item.key ? "settings-nav-link active" : "settings-nav-link"
              }
              onClick={() => setTab(item.key)}
            >
              {item.label}
            </button>
          ))}
        </nav>

        <div className="settings-content">
          {tab === "indexers" && <IndexersView embedded />}
          {tab === "clients" && <ClientsView embedded />}
          {tab === "maintenance" && <MaintenancePanel />}
          {tab === "users" && user.is_admin && <UsersPanel onSelfChanged={onUserChanged} />}
          {tab === "database" && user.is_admin && <DatabasePanel />}

          {(tab === "profile" || tab === "library") && (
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
                        Torznab category IDs used for every indexer. Audio: 3000, 3010
                        (MP3), 3020 (Video), 3030 (Audiobook), 3040 (Lossless), 3050
                        (Other).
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

                    <label className="field-checkbox">
                      <input
                        type="checkbox"
                        checked={form.auto_grab}
                        onChange={(e) => set("auto_grab", e.target.checked)}
                      />
                      <span className="field-label">Auto grab</span>
                    </label>

                    <p className="field-hint field-wide">
                      Preferred format and language guide automatic grabbing. They
                      never hide search results. A stuck download is only dropped once
                      another release is found; 0 hours turns that off.
                    </p>
                  </div>
                </Panel>
              )}

              {tab === "library" && (
                <Panel title="Library">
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
                    </label>

                    <label className="field-checkbox">
                      <input
                        type="checkbox"
                        checked={form.auto_import}
                        onChange={(e) => set("auto_import", e.target.checked)}
                      />
                      <span className="field-label">Auto import</span>
                    </label>

                    <label className="field field-wide">
                      <span className="field-label">Naming format</span>
                      <input
                        type="text"
                        value={form.naming_format}
                        onChange={(e) => set("naming_format", e.target.value)}
                      />
                      <span className="field-hint">
                        Placeholders: {"{artist}"} {"{album}"} {"{year}"} {"{track}"}{" "}
                        {"{title}"} {"{ext}"}
                      </span>
                    </label>

                    <label className="field">
                      <span className="field-label">RSS sync (minutes)</span>
                      <input
                        type="number"
                        min={1}
                        value={form.rss_sync_interval_minutes}
                        onChange={(e) =>
                          set("rss_sync_interval_minutes", Number(e.target.value))
                        }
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