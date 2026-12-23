/** Sorting, grouping and filtering for the Downloads page. */

import type { Download } from "./api";
import type { SortDir } from "./components/SortHeader";

export type GroupBy = "status" | "artist" | "album" | "none";
export type DownloadSortKey = "added" | "name" | "status" | "progress" | "speed" | "ratio" | "size";

export interface DownloadSort {
  key: DownloadSortKey;
  dir: SortDir;
}

export interface DownloadGroup {
  title: string;
  items: Download[];
}

export const GROUPS: Array<{ key: GroupBy; label: string }> = [
  { key: "status", label: "Status" },
  { key: "artist", label: "Artist" },
  { key: "album", label: "Album" },
  { key: "none", label: "No grouping" },
];

export const SORTS: Array<{ key: DownloadSortKey; label: string }> = [
  { key: "added", label: "Newest" },
  { key: "name", label: "Song" },
  { key: "status", label: "Status" },
  { key: "progress", label: "Progress" },
  { key: "speed", label: "Speed" },
  { key: "ratio", label: "Ratio" },
  { key: "size", label: "Size" },
];

const STATUS_ORDER = [
  "error",
  "downloading",
  "metadata",
  "stalled",
  "checking",
  "queued",
  "paused",
  "completed",
  "imported",
];

const UNLINKED = "Not linked to a song";

export function isFinished(item: Download): boolean {
  return item.status === "completed" || item.status === "imported";
}

export function songTitle(item: Download): string {
  return item.tracks.map((track) => track.title).join(", ") || item.name;
}

export function artistName(item: Download): string {
  return [...new Set(item.tracks.map((track) => track.artist?.name).filter(Boolean))].join(", ");
}

export function albumTitle(item: Download): string {
  return [...new Set(item.tracks.map((track) => track.album?.title).filter(Boolean))].join(", ");
}

/** Text sorts read A–Z first; numbers are most useful largest first. */
export function defaultDir(key: DownloadSortKey): SortDir {
  return key === "name" || key === "status" ? "asc" : "desc";
}

function value(item: Download, key: DownloadSortKey): string | number {
  switch (key) {
    case "added":
      return item.added_at ?? 0;
    case "name":
      return songTitle(item);
    case "status":
      return STATUS_ORDER.indexOf(item.status);
    case "progress":
      return item.progress;
    case "speed":
      return item.speed + item.upload_speed;
    case "ratio":
      return item.ratio ?? 0;
    case "size":
      return item.size;
  }
}

function compareText(a: string, b: string): number {
  return a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" });
}

function sortItems(items: Download[], { key, dir }: DownloadSort): Download[] {
  return [...items].sort((a, b) => {
    const left = value(a, key);
    const right = value(b, key);
    const order =
      typeof left === "number" && typeof right === "number"
        ? left - right
        : compareText(String(left), String(right));
    // The name keeps rows from swapping places while speeds change.
    return (dir === "asc" ? order : -order) || compareText(songTitle(a), songTitle(b));
  });
}

function groupTitle(item: Download, groupBy: GroupBy): string {
  switch (groupBy) {
    case "status":
      if (!isFinished(item)) return "Active";
      return item.seeding ? "Seeding" : "Finished";
    case "artist":
      return artistName(item) || UNLINKED;
    case "album":
      if (item.tracks.length === 0) return UNLINKED;
      return albumTitle(item)
        ? [albumTitle(item), artistName(item)].filter(Boolean).join(" – ")
        : "No album";
    case "none":
      return "All downloads";
  }
}

export function groupDownloads(
  items: Download[],
  groupBy: GroupBy,
  sort: DownloadSort,
  search: string,
): DownloadGroup[] {
  const needle = search.trim().toLowerCase();
  const groups = new Map<string, Download[]>();
  for (const item of items) {
    const text = [songTitle(item), artistName(item), albumTitle(item), item.name].join(" ");
    if (needle && !text.toLowerCase().includes(needle)) continue;
    const title = groupTitle(item, groupBy);
    groups.set(title, [...(groups.get(title) ?? []), item]);
  }

  const last = ["No album", UNLINKED];
  const order =
    groupBy === "status"
      ? (title: string) => ["Active", "Seeding", "Finished"].indexOf(title)
      : (title: string) => last.indexOf(title);
  return [...groups]
    .sort(([a], [b]) => order(a) - order(b) || compareText(a, b))
    .map(([title, members]) => ({ title, items: sortItems(members, sort) }));
}

const STORAGE_KEY = "trackarr.downloads";

export function loadLayout(): { groupBy: GroupBy; sort: DownloadSort } {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}");
    const key = SORTS.find((item) => item.key === saved.sort?.key)?.key ?? "added";
    return {
      groupBy: GROUPS.find((item) => item.key === saved.groupBy)?.key ?? "status",
      sort: { key, dir: saved.sort?.dir === "asc" ? "asc" : "desc" },
    };
  } catch {
    return { groupBy: "status", sort: { key: "added", dir: "desc" } };
  }
}

export function saveLayout(layout: { groupBy: GroupBy; sort: DownloadSort }) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(layout));
  } catch {
    // Storage can be blocked; the choice then lasts until the page is left.
  }
}
