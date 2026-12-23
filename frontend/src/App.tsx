import { useEffect, useState, type ReactNode } from "react";
import { api, type SystemStatus } from "./api";
import ActivityView from "./views/ActivityView";
import AddTrackView from "./views/AddTrackView";
import AlbumsView from "./views/AlbumsView";
import ArtistsView from "./views/ArtistsView";
import DashboardView from "./views/DashboardView";
import DownloadsView from "./views/DownloadsView";
import ImportView from "./views/ImportView";
import SettingsView from "./views/SettingsView";
import TracksView from "./views/TracksView";
import {
  ActivityIcon,
  AlbumIcon,
  DownloadIcon,
  HomeIcon,
  ImportIcon,
  MusicIcon,
  PlusIcon,
  SettingsIcon,
  UsersIcon,
} from "./components/Icons";

type View =
  | "dashboard"
  | "tracks"
  | "albums"
  | "add"
  | "import"
  | "artists"
  | "downloads"
  | "activity"
  | "settings";

const NAV_ITEMS: Array<{ key: View; label: string; icon: ReactNode; sub?: boolean }> = [
  { key: "dashboard", label: "Dashboard", icon: <HomeIcon /> },
  { key: "tracks", label: "Tracks", icon: <MusicIcon /> },
  { key: "add", label: "Add Track", icon: <PlusIcon />, sub: true },
  { key: "albums", label: "Albums", icon: <AlbumIcon /> },
  { key: "artists", label: "Artists", icon: <UsersIcon /> },
  { key: "import", label: "Import", icon: <ImportIcon /> },
  { key: "downloads", label: "Downloads", icon: <DownloadIcon /> },
  { key: "activity", label: "Activity", icon: <ActivityIcon /> },
  { key: "settings", label: "Settings", icon: <SettingsIcon /> },
];

export default function App() {
  const [view, setView] = useState<View>("dashboard");
  const [status, setStatus] = useState<SystemStatus | null>(null);

  useEffect(() => {
    api.status().then(setStatus).catch(() => undefined);
  }, []);

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <img className="brand-mark" src="/logo.png" alt="" />
          <span className="brand-name">Trackarr</span>
        </div>

        <nav className="sidenav">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.key}
              className={`nav-link${item.sub ? " nav-sub" : ""}${view === item.key ? " active" : ""}`}
              onClick={() => setView(item.key)}
            >
              <span className="nav-icon">{item.icon}</span>
              <span>{item.label}</span>
            </button>
          ))}
        </nav>

        <div className="sidebar-status">
          {status ? (
            <>
              <span className={`dot dot-${status.status === "ok" ? "ok" : "bad"}`} />
              v{status.version} · {status.status}
            </>
          ) : (
            <>
              <span className="dot dot-bad" /> connecting…
            </>
          )}
        </div>
        <div className="sidebar-credit">Created by: Daeshan</div>
      </aside>

      <main className="content">
        {view === "dashboard" && <DashboardView />}
        {view === "tracks" && <TracksView onAddTrack={() => setView("add")} />}
        {view === "albums" && <AlbumsView />}
        {view === "add" && <AddTrackView onViewLibrary={() => setView("tracks")} />}
        {view === "import" && <ImportView onImported={() => setView("tracks")} />}
        {view === "downloads" && <DownloadsView />}
        {view === "activity" && <ActivityView />}
        {view === "artists" && <ArtistsView />}
        {view === "settings" && <SettingsView />}
      </main>
    </div>
  );
}
