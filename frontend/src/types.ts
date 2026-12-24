/** The data the server sends and expects; matches ``backend/app/schemas``. */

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
  root_folder: string | null;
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
  indexer_id: number | null;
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
  user: { id: number; username: string; display_name: string | null } | null;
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
  create_folders: boolean;
  recycle_bin: string;
  recycle_bin_days: number;
  auto_grab: boolean;
  upgrade_quality: boolean;
  categories: string;
  allowed_qualities: string;
  min_seeders: number;
  stalled_timeout_hours: number;
  seed_ratio: number;
  preferred_format: string;
  preferred_language: string;
  preferred_countries: string;
  naming_format: string;
  library_dir: string;
  rss_sync_interval_minutes: number;
  wanted_search_interval_hours: number;
  import_scan_interval_seconds: number;
}

export interface RootFolder {
  path: string;
  free: number | null;
  total: number | null;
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
  /** What to call this person; use ``nameOf`` to show it. */
  display_name: string | null;
  is_admin: boolean;
  permissions: Permission[];
  must_change: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface UserForm {
  username: string;
  display_name: string;
  password: string;
  is_admin: boolean;
  permissions: Permission[];
}

export interface ImportScanResult {
  items: number;
  files: number;
  imported: number;
  skipped: number;
  unmatched: number;
  failed: number;
}

export interface RssSyncResult {
  items: number;
  stored: number;
  grabbed: number;
  errors: string[];
}

export interface MetadataResult {
  albums: number;
  not_found: number;
  merged: number;
  errors: string[];
}

/** A download client as sent to the server. Secrets left out stay unchanged. */
export interface DownloadClientInput {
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
}
