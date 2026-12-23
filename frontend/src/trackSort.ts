/** Sorting for the Tracks page. */

import type { Track } from "./api";
import type { SortDir } from "./components/SortHeader";

export type TrackSortKey = "title" | "artist" | "album" | "status" | "added";

export interface TrackSort {
  key: TrackSortKey;
  dir: SortDir;
}

export const TRACK_SORTS: Array<TrackSort & { label: string }> = [
  { key: "added", dir: "desc", label: "Recently added" },
  { key: "added", dir: "asc", label: "Oldest added" },
  { key: "title", dir: "asc", label: "Title (A–Z)" },
  { key: "title", dir: "desc", label: "Title (Z–A)" },
  { key: "artist", dir: "asc", label: "Artist (A–Z)" },
  { key: "artist", dir: "desc", label: "Artist (Z–A)" },
  { key: "album", dir: "asc", label: "Album (A–Z)" },
  { key: "album", dir: "desc", label: "Album (Z–A)" },
  { key: "status", dir: "asc", label: "Wanted first" },
  { key: "status", dir: "desc", label: "Imported first" },
];

const STORAGE_KEY = "trackarr.trackSort";
const STATUS_ORDER = ["wanted", "skipped", "imported"];

export function sortId({ key, dir }: TrackSort): string {
  return `${key}-${dir}`;
}

export function findSort(id: string | null): TrackSort {
  return TRACK_SORTS.find((sort) => sortId(sort) === id) ?? TRACK_SORTS[0];
}

export function loadSort(): TrackSort {
  try {
    return findSort(localStorage.getItem(STORAGE_KEY));
  } catch {
    return TRACK_SORTS[0];
  }
}

export function saveSort(sort: TrackSort) {
  try {
    localStorage.setItem(STORAGE_KEY, sortId(sort));
  } catch {
    // Storage can be blocked; the choice then lasts until the page is left.
  }
}

function compare(a: string | number | null, b: string | number | null): number {
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b), undefined, { numeric: true, sensitivity: "base" });
}

function value(track: Track, key: TrackSortKey): string | number | null {
  switch (key) {
    case "title":
      return track.title;
    case "artist":
      return track.artist?.name ?? null;
    case "album":
      return track.album?.title ?? null;
    case "status":
      return STATUS_ORDER.indexOf(track.status);
    case "added":
      return track.added_at;
  }
}

export function sortTracks(tracks: Track[], { key, dir }: TrackSort): Track[] {
  // Missing values go last in either direction.
  function by(
    a: string | number | null,
    b: string | number | null,
    direction: SortDir = "asc",
  ): number {
    if (a === null || b === null) return Number(a === null) - Number(b === null);
    return direction === "asc" ? compare(a, b) : -compare(a, b);
  }

  // Ties always read naturally: by artist, then album in playing order.
  return [...tracks].sort(
    (a, b) =>
      by(value(a, key), value(b, key), dir) ||
      by(value(a, "artist"), value(b, "artist")) ||
      by(value(a, "album"), value(b, "album")) ||
      by(a.disc_number ?? 1, b.disc_number ?? 1) ||
      by(a.track_number, b.track_number) ||
      by(a.title, b.title),
  );
}
