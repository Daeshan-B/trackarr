import { useCallback, useEffect, useState, type ReactNode } from "react";
import { SIGNED_OUT_EVENT, api, type Permission, type SystemStatus, type User } from "./api";
import { errorMessage } from "./messages";
import { UserContext, isAllowed, nameOf } from "./auth";
import AccountView from "./views/AccountView";
import ActivityView from "./views/ActivityView";
import AddTrackView from "./views/AddTrackView";
import AlbumsView from "./views/AlbumsView";
import ArtistsView from "./views/ArtistsView";
import DashboardView from "./views/DashboardView";
import DownloadsView from "./views/DownloadsView";
import ImportView from "./views/ImportView";
import LoginView, { SetupView } from "./views/LoginView";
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
  | "settings"
  | "account";

const NAV_ITEMS: Array<{
  key: View;
  label: string;
  icon: ReactNode;
  sub?: boolean;
  needs?: Permission;
}> = [
  { key: "dashboard", label: "Dashboard", icon: <HomeIcon /> },
  { key: "tracks", label: "Tracks", icon: <MusicIcon /> },
  { key: "add", label: "Add Track", icon: <PlusIcon />, sub: true, needs: "request" },
  { key: "albums", label: "Albums", icon: <AlbumIcon /> },
  { key: "artists", label: "Artists", icon: <UsersIcon /> },
  { key: "import", label: "Import", icon: <ImportIcon />, needs: "request" },
  { key: "downloads", label: "Downloads", icon: <DownloadIcon /> },
  { key: "activity", label: "Activity", icon: <ActivityIcon /> },
  { key: "settings", label: "Settings", icon: <SettingsIcon />, needs: "settings" },
];

export default function App() {
  // ``undefined`` until the server has said who is signed in.
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .me()
      .then(setUser)
      .catch((err) => setError(errorMessage(err)));
    const onSignedOut = () => setUser(null);
    window.addEventListener(SIGNED_OUT_EVENT, onSignedOut);
    return () => window.removeEventListener(SIGNED_OUT_EVENT, onSignedOut);
  }, []);

  const signOut = useCallback(async () => {
    await api.logout().catch(() => undefined);
    setUser(null);
  }, []);

  if (user === undefined) {
    return <p className="loading">{error ? `Could not reach Trackarr: ${error}` : "Loading…"}</p>;
  }
  if (user === null) return <LoginView onSignedIn={setUser} />;
  if (user.must_change) return <SetupView user={user} onDone={setUser} onSignOut={signOut} />;
  return (
    <UserContext.Provider value={user}>
      <Shell key={user.id} user={user} onUserChanged={setUser} onSignOut={signOut} />
    </UserContext.Provider>
  );
}

function Shell({
  user,
  onUserChanged,
  onSignOut,
}: {
  user: User;
  onUserChanged: (user: User) => void;
  onSignOut: () => void;
}) {
  const [view, setView] = useState<View>("dashboard");
  const [status, setStatus] = useState<SystemStatus | null>(null);

  useEffect(() => {
    api
      .status()
      .then(setStatus)
      .catch(() => undefined);
  }, []);

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <img className="brand-mark" src="/logo.png" alt="" />
          <span className="brand-name">Trackarr</span>
        </div>

        <nav className="sidenav">
          {NAV_ITEMS.filter((item) => !item.needs || isAllowed(user, item.needs)).map((item) => (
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

        <div className="sidebar-user">
          <button
            type="button"
            className={`link-button${view === "account" ? " active" : ""}`}
            title="My account"
            onClick={() => setView("account")}
          >
            <UsersIcon />
            <span>{nameOf(user)}</span>
          </button>
          <button type="button" className="link-button" onClick={onSignOut}>
            Sign out
          </button>
        </div>
        <div className="sidebar-status">
          {status ? (
            <>
              <span className={`dot dot-${status.status === "ok" ? "ok" : "bad"}`} />v
              {status.version} · {status.status}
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
        {view === "import" && <ImportView onViewLibrary={() => setView("tracks")} />}
        {view === "downloads" && <DownloadsView />}
        {view === "activity" && <ActivityView />}
        {view === "artists" && <ArtistsView />}
        {view === "settings" && <SettingsView onUserChanged={onUserChanged} />}
        {view === "account" && <AccountView onChanged={onUserChanged} onSignOut={onSignOut} />}
      </main>
    </div>
  );
}
