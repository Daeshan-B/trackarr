/** Every request the app makes to the server. */

import type {
  SystemStatus,
  Artist,
  AlbumSummary,
  AlbumDetail,
  Track,
  ReleaseDetail,
  RecordingSearchItem,
  RecordingDetail,
  TrackAddResult,
  Indexer,
  ProwlarrConfig,
  ProwlarrTestResult,
  ProwlarrSyncResult,
  IndexerTestResult,
  TrackSearchResponse,
  GrabResult,
  AutoSearchResult,
  DownloadClient,
  DownloadClientTestResult,
  Download,
  Downloads,
  HistoryEntry,
  WantedSearchResult,
  Dashboard,
  Settings,
  RootFolder,
  QualityOptions,
  EmptyItems,
  DatabaseValue,
  DatabaseRow,
  DatabasePage,
  ImportPreviewResult,
  ImportRunResult,
  User,
  UserForm,
  ImportScanResult,
  RssSyncResult,
  MetadataResult,
  DownloadClientInput,
} from "./types";

export * from "./types";

/** Fired when the server no longer accepts the session. */
export const SIGNED_OUT_EVENT = "trackarr:signed-out";

/** Call the server and read its answer; throws with the server's own message. */
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/api/v1/auth/")) {
      window.dispatchEvent(new Event(SIGNED_OUT_EVENT));
    }
    let detail = res.statusText;
    try {
      const body = await res.json();
      if (body?.detail) {
        detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // ignore body parse failures
    }
    throw new Error(detail);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

function jsonBody(body: unknown): RequestInit {
  return { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

export const api = {
  /** The signed-in user, or ``null`` when nobody is. */
  me: async (): Promise<User | null> => {
    const res = await fetch("/api/v1/auth/me");
    if (res.status === 401) return null;
    if (!res.ok) throw new Error(res.statusText || `HTTP ${res.status}`);
    return res.json();
  },
  login: (username: string, password: string) =>
    request<User>("/api/v1/auth/login", { method: "POST", ...jsonBody({ username, password }) }),
  logout: () => request<void>("/api/v1/auth/logout", { method: "POST" }),
  changeLogin: (data: {
    current_password: string;
    username: string;
    password: string;
    display_name?: string;
  }) =>
    request<User>("/api/v1/auth/me", {
      method: "PUT",
      ...jsonBody(data),
    }),
  changeDisplayName: (display_name: string) =>
    request<User>("/api/v1/auth/me/profile", { method: "PUT", ...jsonBody({ display_name }) }),
  users: () => request<User[]>("/api/v1/users"),
  createUser: (form: UserForm) =>
    request<User>("/api/v1/users", { method: "POST", ...jsonBody(form) }),
  updateUser: (id: number, form: UserForm) =>
    request<User>(`/api/v1/users/${id}`, { method: "PUT", ...jsonBody(form) }),
  deleteUser: (id: number) => request<void>(`/api/v1/users/${id}`, { method: "DELETE" }),

  status: () => request<SystemStatus>("/api/v1/system/status"),
  dashboard: () => request<Dashboard>("/api/v1/system/dashboard"),

  scanImports: () =>
    request<ImportScanResult>("/api/v1/system/actions/scan-imports", { method: "POST" }),
  searchWanted: (force = false) =>
    request<WantedSearchResult>(
      `/api/v1/system/actions/search-wanted${force ? "?force=true" : ""}`,
      { method: "POST" },
    ),
  rssSync: () => request<RssSyncResult>("/api/v1/system/actions/rss-sync", { method: "POST" }),
  moveFiles: () =>
    request<{ moved: number; errors: string[] }>("/api/v1/system/actions/move-files", {
      method: "POST",
    }),

  refreshMetadata: () =>
    request<MetadataResult>("/api/v1/system/actions/refresh-metadata", { method: "POST" }),
  previewEmpty: () => request<EmptyItems>("/api/v1/system/actions/remove-empty"),
  removeEmpty: () => request<EmptyItems>("/api/v1/system/actions/remove-empty", { method: "POST" }),

  databaseTables: () => request<{ name: string; rows: number }[]>("/api/v1/database"),
  databaseRows: (table: string, search: string, offset: number, limit: number) =>
    request<DatabasePage>(
      `/api/v1/database/${table}?${new URLSearchParams({
        search,
        offset: String(offset),
        limit: String(limit),
      })}`,
    ),
  updateDatabaseRow: (table: string, id: number, values: Record<string, DatabaseValue>) =>
    request<DatabaseRow>(`/api/v1/database/${table}/${id}`, {
      method: "PUT",
      ...jsonBody({ values }),
    }),
  databaseImpact: (table: string, id: number) =>
    request<Record<string, number>>(`/api/v1/database/${table}/${id}/impact`),
  deleteDatabaseRow: (table: string, id: number) =>
    request<void>(`/api/v1/database/${table}/${id}`, { method: "DELETE" }),
  backupDatabase: () => request<{ file: string }>("/api/v1/database/backup", { method: "POST" }),

  removeDownload: (item: Download, deleteFiles: boolean) =>
    request<void>(
      `/api/v1/downloads/${item.client_id}/${encodeURIComponent(item.id)}?delete_files=${deleteFiles}`,
      { method: "DELETE" },
    ),
  retryDownload: (item: Download) =>
    request<{ replaced: number; message: string }>(
      `/api/v1/downloads/${item.client_id}/${encodeURIComponent(item.id)}/retry`,
      { method: "POST" },
    ),
  downloads: () => request<Downloads>("/api/v1/downloads"),

  history: (limit = 50) => request<HistoryEntry[]>(`/api/v1/history?limit=${limit}`),

  tracks: (status?: string) =>
    request<Track[]>(`/api/v1/tracks${status ? `?status=${encodeURIComponent(status)}` : ""}`),

  addTrack: (recordingMbid: string, releaseMbid?: string | null) =>
    request<TrackAddResult>("/api/v1/tracks", {
      method: "POST",
      ...jsonBody({ recording_mbid: recordingMbid, release_mbid: releaseMbid ?? null }),
    }),

  deleteTrack: (id: number) => request<void>(`/api/v1/tracks/${id}`, { method: "DELETE" }),

  searchTrack: (id: number) =>
    request<TrackSearchResponse>(`/api/v1/tracks/${id}/search`, { method: "POST" }),

  grabTrack: (id: number, releaseId: number) =>
    request<GrabResult>(`/api/v1/tracks/${id}/grab`, {
      method: "POST",
      ...jsonBody({ release_id: releaseId }),
    }),

  autoSearchTrack: (id: number) =>
    request<AutoSearchResult>(`/api/v1/tracks/${id}/auto-search`, { method: "POST" }),

  artists: () => request<Artist[]>("/api/v1/artists"),

  updateArtist: (id: number, root_folder: string | null) =>
    request<Artist>(`/api/v1/artists/${id}`, { method: "PUT", ...jsonBody({ root_folder }) }),

  albums: () => request<AlbumSummary[]>("/api/v1/albums"),

  album: (id: number) => request<AlbumDetail>(`/api/v1/albums/${id}`),

  deleteAlbum: (id: number) => request<void>(`/api/v1/albums/${id}`, { method: "DELETE" }),
  requestSongs: (torrentId: number, files: string[]) =>
    request<{ requested: number }>(`/api/v1/albums/torrents/${torrentId}/request`, {
      method: "POST",
      ...jsonBody({ files }),
    }),

  searchRecordings: (artist: string, title: string, allCountries = false) =>
    request<RecordingSearchItem[]>(
      `/api/v1/musicbrainz/recordings?artist=${encodeURIComponent(artist)}&title=${encodeURIComponent(title)}${allCountries ? "&countries=all" : ""}`,
    ),

  recording: (mbid: string, allCountries = false) =>
    request<RecordingDetail>(
      `/api/v1/musicbrainz/recordings/${mbid}${allCountries ? "?countries=all" : ""}`,
    ),

  release: (mbid: string) => request<ReleaseDetail>(`/api/v1/musicbrainz/releases/${mbid}`),

  prowlarr: () => request<ProwlarrConfig>("/api/v1/prowlarr"),

  updateProwlarr: (data: { url?: string; api_key?: string | null; enabled?: boolean }) =>
    request<ProwlarrConfig>("/api/v1/prowlarr", { method: "PUT", ...jsonBody(data) }),

  testProwlarr: () => request<ProwlarrTestResult>("/api/v1/prowlarr/test", { method: "POST" }),

  syncProwlarr: () => request<ProwlarrSyncResult>("/api/v1/prowlarr/sync", { method: "POST" }),

  indexers: () => request<Indexer[]>("/api/v1/indexers"),

  deleteIndexer: (id: number) => request<void>(`/api/v1/indexers/${id}`, { method: "DELETE" }),

  testAllIndexers: () =>
    request<{
      results: { id: number; name: string; ok: boolean; error: string | null }[];
      ok: number;
      failed: number;
    }>("/api/v1/indexers/test-all", { method: "POST" }),

  testIndexer: (id: number) =>
    request<IndexerTestResult>(`/api/v1/indexers/${id}/test`, { method: "POST" }),

  clients: () => request<DownloadClient[]>("/api/v1/download-clients"),

  createClient: (data: DownloadClientInput) =>
    request<DownloadClient>("/api/v1/download-clients", { method: "POST", ...jsonBody(data) }),

  updateClient: (id: number, data: Partial<DownloadClientInput>) =>
    request<DownloadClient>(`/api/v1/download-clients/${id}`, {
      method: "PUT",
      ...jsonBody(data),
    }),

  deleteClient: (id: number) =>
    request<void>(`/api/v1/download-clients/${id}`, { method: "DELETE" }),

  testClient: (id: number) =>
    request<DownloadClientTestResult>(`/api/v1/download-clients/${id}/test`, { method: "POST" }),

  /** Test a form. ``editingId`` fills in the saved secrets the form left out. */
  testClientConfig: (data: DownloadClientInput, editingId: number | null) =>
    request<DownloadClientTestResult>(
      `/api/v1/download-clients/test${editingId ? `?client_id=${editingId}` : ""}`,
      {
        method: "POST",
        ...jsonBody(data),
      },
    ),

  settings: () => request<Settings>("/api/v1/settings"),

  rootFolder: () => request<RootFolder>("/api/v1/settings/root-folder"),

  qualities: () => request<QualityOptions>("/api/v1/settings/qualities"),

  updateSettings: (data: Partial<Settings>) =>
    request<Settings>("/api/v1/settings", { method: "PUT", ...jsonBody(data) }),

  previewImport: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ImportPreviewResult>("/api/v1/import/preview", { method: "POST", body: form });
  },

  runImport: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ImportRunResult>("/api/v1/import", { method: "POST", body: form });
  },
};
