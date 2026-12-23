export interface SystemStatus {
  app: string;
  version: string;
  status: string;
  database: string;
  time: string;
}

export interface Artist {
  id: number;
  mbid: string | null;
  name: string;
}

export interface Album {
  id: number;
  mbid: string | null;
  title: string;
  album_type: string;
  year: number | null;
}

export interface AlbumSummary extends Album {
  artist: Artist | null;
  track_count: number;
  wanted_count: number;
  imported_count: number;
  has_torrent: boolean;
}

export interface TorrentSong {
  file: string;
  title: string;
  track_number: number | null;
  disc_number: number | null;
  size: number;
  status: "available" | "requested" | "imported";
}

export interface AlbumTorrent {
  id: number;
  title: string;
  songs: TorrentSong[];
}

export interface AlbumDetail extends AlbumSummary {
  tracks: Track[];
  saved_torrents: AlbumTorrent[];
}

export interface Track {
  id: number;
  mbid: string | null;
  title: string;
  status: string;
  track_number: number | null;
  disc_number: number | null;
  isrc: string | null;
  file_path: string | null;
  file_format: string | null;
  bitrate: number | null;
  added_at: string;
  artist: Artist | null;
  album: Album | null;
}

export interface ReleaseOption {
  id: string;
  title: string | null;
  date: string | null;
  country: string | null;
  status: string | null;
  album_type: string | null;
  track_count: number | null;
  format: string | null;
  label: string | null;
  catalog_number: string | null;
  barcode: string | null;
  track_number: number | null;
  disc_number: number | null;
}

export interface ReleaseMedium {
  position: number | null;
  format: string | null;
  track_count: number | null;
  tracks: {
    position: number | null;
    title: string | null;
    length_ms: number | null;
    recording_id: string | null;
  }[];
}

export interface ReleaseDetail {
  id: string;
  title: string | null;
  date: string | null;
  country: string | null;
  status: string | null;
  barcode: string | null;
  album_type: string | null;
  disambiguation: string | null;
  track_count: number | null;
  format: string | null;
  label: string | null;
  catalog_number: string | null;
  has_cover_art: boolean;
  media: ReleaseMedium[];
}

export interface RecordingSearchItem {
  id: string;
  title: string | null;
  artist: string | null;
  disambiguation: string | null;
  isrcs: string[];
  length_ms: number | null;
  score: number | null;
  version: string | null;
  first_release_date: string | null;
  releases: ReleaseOption[];
}

export interface RecordingDetail {
  id: string;
  title: string | null;
  artist: string | null;
  disambiguation: string | null;
  isrcs: string[];
  length_ms: number | null;
  first_release_date: string | null;
  releases: ReleaseOption[];
}

export interface TrackAddResult {
  track: Track;
  created: boolean;
}

export interface Indexer {
  id: number;
  name: string;
  url: string;
  enabled: boolean;
  prowlarr_id: number | null;
  last_error: string | null;
  last_checked_at: string | null;
  has_api_key: boolean;
}

export interface ProwlarrConfig {
  url: string;
  enabled: boolean;
  has_api_key: boolean;
  last_synced_at: string | null;
  last_error: string | null;
  last_indexer_count: number | null;
}

export interface ProwlarrTestResult {
  indexers: number;
  enabled: number;
}

export interface ProwlarrSyncResult {
  added: number;
  updated: number;
  removed: number;
  errors: string[];
}

export interface IndexerTestResult {
  server: string | null;
  limits: { max: number | null; default: number | null };
  categories: { id: number | null; name: string | null }[];
  search: Record<string, { available: string | null; supported_params: string[] }>;
}

export interface Release {
  id: number;
  track_id: number;
  indexer_id: number;
  title: string;
  guid: string | null;
  info_hash: string | null;
  size: number | null;
  seeders: number | null;
  leechers: number | null;
  download_url: string | null;
  quality: string | null;
  published_at: string | null;
  grabbed: boolean;
  indexer: { id: number; name: string } | null;
}

export interface TrackSearchResponse {
  releases: Release[];
  errors: string[];
}

export interface GrabResult {
  message: string;
  release: Release;
}

export interface AutoSearchResult {
  found: number;
  grabbed: number;
  errors: string[];
  message: string;
  release: Release | null;
}

export interface DownloadClient {
  id: number;
  type: string;
  name: string;
  host: string;
  port: number | null;
  base_url: string | null;
  username: string | null;
  category: string;
  remote_path: string | null;
  enabled: boolean;
  has_password: boolean;
  has_api_key: boolean;
}

export interface DownloadClientTestResult {
  version: string | null;
}

export type DownloadStatus =
  | "downloading"
  | "stalled"
  | "metadata"
  | "queued"
  | "paused"
  | "checking"
  | "completed"
  | "imported"
  | "error";

export interface Download {
  id: string;
  name: string;
  client: string;
  client_id: number;
  status: DownloadStatus;
  progress: number;
  size: number;
  downloaded: number;
  speed: number;
  eta: number | null;
  seeds: number | null;
  peers: number | null;
  message: string | null;
  seeding: boolean;
  upload_speed: number;
  uploaded: number;
  ratio: number | null;
  /** Unix seconds. */
  added_at: number | null;
  tracks: Track[];
}

export interface Downloads {
  clients: number;
  items: Download[];
  errors: { client: string; message: string }[];
}

export interface HistoryEntry {
  id: number;
  track_id: number | null;
  event: string;
  message: string | null;
  added_at: string;
}

export interface WantedSearchResult {
  searched: number;
  found: number;
  grabbed: number;
  downloading: number;
  errors: string[];
}

export interface Dashboard {
  tracks: {
    total: number;
    wanted: number;
    imported: number;
    skipped: number;
  };
  artists: number;
  albums: number;
  indexers: number;
  download_clients: number;
}

export interface Settings {
  import_mode: string;
  auto_import: boolean;
  auto_grab: boolean;
  categories: string;
  allowed_qualities: string;
  min_seeders: number;
  stalled_timeout_hours: number;
  preferred_format: string;
  preferred_language: string;
  naming_format: string;
  rss_sync_interval_minutes: number;
  wanted_search_interval_hours: number;
  import_scan_interval_seconds: number;
}

export interface QualityGroup {
  name: string;
  qualities: string[];
}

export interface QualityOptions {
  groups: QualityGroup[];
  presets: QualityGroup[];
}

export interface EmptyItems {
  tracks: string[];
  albums: string[];
  artists: string[];
  downloading: number;
}

export type DatabaseValue = string | number | boolean | null | object;

export interface DatabaseColumn {
  name: string;
  kind: "text" | "integer" | "boolean" | "datetime" | "json";
  nullable: boolean;
  editable: boolean;
  choices: string[] | null;
}

export type DatabaseRow = Record<string, DatabaseValue> & { id: number };

export interface DatabasePage {
  columns: DatabaseColumn[];
  rows: DatabaseRow[];
  total: number;
}

export interface ImportPreviewRow {
  artist: string;
  title: string;
  album: string | null;
  year: number | null;
}

export interface ImportPreviewResult {
  rows: ImportPreviewRow[];
  total: number;
  valid: number;
  invalid: number;
  duplicates: number;
  errors: string[];
}

export interface ImportRunResult {
  converted: number;
  total: number;
  invalid: number;
  duplicates: number;
  conversion_errors: string[];
  added: number;
  existing: number;
  failed: number;
  errors: string[];
}

export type Permission = "request" | "delete" | "settings";

export interface User {
  id: number;
  username: string;
  is_admin: boolean;
  permissions: Permission[];
  must_change: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface UserForm {
  username: string;
  password: string;
  is_admin: boolean;
  permissions: Permission[];
}

/** Fired when the server no longer accepts the session. */
export const SIGNED_OUT_EVENT = "trackarr:signed-out";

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
  changeLogin: (current_password: string, username: string, password: string) =>
    request<User>("/api/v1/auth/me", {
      method: "PUT",
      ...jsonBody({ current_password, username, password }),
    }),
  users: () => request<User[]>("/api/v1/users"),
  createUser: (form: UserForm) =>
    request<User>("/api/v1/users", { method: "POST", ...jsonBody(form) }),
  updateUser: (id: number, form: UserForm) =>
    request<User>(`/api/v1/users/${id}`, { method: "PUT", ...jsonBody(form) }),
  deleteUser: (id: number) => request<void>(`/api/v1/users/${id}`, { method: "DELETE" }),

  status: () => request<SystemStatus>("/api/v1/system/status"),
  dashboard: () => request<Dashboard>("/api/v1/system/dashboard"),

  scanImports: () =>
    request<{ items: number; files: number; imported: number; skipped: number; unmatched: number; failed: number }>(
      "/api/v1/system/actions/scan-imports",
      { method: "POST" },
    ),
  searchWanted: (force = false) =>
    request<WantedSearchResult>(
      `/api/v1/system/actions/search-wanted${force ? "?force=true" : ""}`,
      { method: "POST" },
    ),
  rssSync: () => request<{ items: number; stored: number; grabbed: number; errors: string[] }>(
    "/api/v1/system/actions/rss-sync",
    { method: "POST" },
  ),
  refreshMetadata: () => request<{ albums: number; not_found: number; merged: number; errors: string[] }>(
    "/api/v1/system/actions/refresh-metadata",
    { method: "POST" },
  ),
  previewEmpty: () => request<EmptyItems>("/api/v1/system/actions/remove-empty"),
  removeEmpty: () =>
    request<EmptyItems>("/api/v1/system/actions/remove-empty", { method: "POST" }),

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

  albums: () => request<AlbumSummary[]>("/api/v1/albums"),

  album: (id: number) => request<AlbumDetail>(`/api/v1/albums/${id}`),

  deleteAlbum: (id: number) => request<void>(`/api/v1/albums/${id}`, { method: "DELETE" }),
  requestSongs: (torrentId: number, files: string[]) =>
    request<{ requested: number }>(`/api/v1/albums/torrents/${torrentId}/request`, {
      method: "POST",
      ...jsonBody({ files }),
    }),

  searchRecordings: (artist: string, title: string) =>
    request<RecordingSearchItem[]>(
      `/api/v1/musicbrainz/recordings?artist=${encodeURIComponent(artist)}&title=${encodeURIComponent(title)}`,
    ),

  recording: (mbid: string) => request<RecordingDetail>(`/api/v1/musicbrainz/recordings/${mbid}`),

  release: (mbid: string) => request<ReleaseDetail>(`/api/v1/musicbrainz/releases/${mbid}`),

  prowlarr: () => request<ProwlarrConfig>("/api/v1/prowlarr"),

  updateProwlarr: (data: { url?: string; api_key?: string | null; enabled?: boolean }) =>
    request<ProwlarrConfig>("/api/v1/prowlarr", { method: "PUT", ...jsonBody(data) }),

  testProwlarr: () =>
    request<ProwlarrTestResult>("/api/v1/prowlarr/test", { method: "POST" }),

  syncProwlarr: () =>
    request<ProwlarrSyncResult>("/api/v1/prowlarr/sync", { method: "POST" }),

  indexers: () => request<Indexer[]>("/api/v1/indexers"),

  createIndexer: (data: {
    name: string;
    url: string;
    api_key?: string | null;
    enabled?: boolean;
  }) => request<Indexer>("/api/v1/indexers", { method: "POST", ...jsonBody(data) }),

  updateIndexer: (
    id: number,
    data: Partial<{
      name: string;
      url: string;
      api_key: string | null;
      enabled: boolean;
    }>,
  ) => request<Indexer>(`/api/v1/indexers/${id}`, { method: "PUT", ...jsonBody(data) }),

  deleteIndexer: (id: number) => request<void>(`/api/v1/indexers/${id}`, { method: "DELETE" }),

  testIndexer: (id: number) =>
    request<IndexerTestResult>(`/api/v1/indexers/${id}/test`, { method: "POST" }),

  testIndexerConfig: (data: {
    name: string;
    url: string;
    api_key?: string | null;
    enabled?: boolean;
  }) =>
    request<IndexerTestResult>("/api/v1/indexers/test", { method: "POST", ...jsonBody(data) }),

  clients: () => request<DownloadClient[]>("/api/v1/download-clients"),

  createClient: (data: {
    type: string;
    name: string;
    host: string;
    port?: number | null;
    base_url?: string | null;
    username?: string | null;
    password?: string | null;
    api_key?: string | null;
    category?: string;
    remote_path?: string | null;
    enabled?: boolean;
  }) => request<DownloadClient>("/api/v1/download-clients", { method: "POST", ...jsonBody(data) }),

  updateClient: (
    id: number,
    data: Partial<{
      type: string;
      name: string;
      host: string;
      port: number | null;
      base_url: string | null;
      username: string | null;
      password: string | null;
      api_key: string | null;
      category: string;
      remote_path: string | null;
      enabled: boolean;
    }>,
  ) => request<DownloadClient>(`/api/v1/download-clients/${id}`, {
    method: "PUT",
    ...jsonBody(data),
  }),

  deleteClient: (id: number) =>
    request<void>(`/api/v1/download-clients/${id}`, { method: "DELETE" }),

  testClient: (id: number) =>
    request<DownloadClientTestResult>(`/api/v1/download-clients/${id}/test`, { method: "POST" }),

  testClientConfig: (data: {
    type: string;
    name: string;
    host: string;
    port?: number | null;
    base_url?: string | null;
    username?: string | null;
    password?: string | null;
    api_key?: string | null;
    category?: string;
    remote_path?: string | null;
    enabled?: boolean;
  }) =>
    request<DownloadClientTestResult>("/api/v1/download-clients/test", {
      method: "POST",
      ...jsonBody(data),
    }),

  settings: () => request<Settings>("/api/v1/settings"),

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
