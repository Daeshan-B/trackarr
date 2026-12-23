/** Turns results and errors into text for people. */

import type { ImportScanResult, MetadataResult, RssSyncResult, WantedSearchResult } from "./api";

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

export function plural(amount: number, noun: string): string {
  return `${amount} ${noun}${amount === 1 ? "" : "s"}`;
}

/** Join the parts that say something, or fall back when there is nothing to say. */
export function sentence(parts: Array<string | false>, fallback: string): string {
  const text = parts.filter(Boolean).join(", ");
  return text ? `${text.charAt(0).toUpperCase()}${text.slice(1)}.` : fallback;
}

export function describeSearch(result: WantedSearchResult): string {
  return sentence(
    [
      result.searched > 0 && `searched ${plural(result.searched, "track")}`,
      result.searched > 0 && `found ${plural(result.found, "release")}`,
      result.searched > 0 && `grabbed ${result.grabbed}`,
      result.downloading > 0 && `${result.downloading} already downloading`,
      result.errors.length > 0 && `${plural(result.errors.length, "indexer problem")}`,
    ],
    "No wanted tracks to search for.",
  );
}

export function describeScan(result: ImportScanResult): string {
  return sentence(
    [
      result.imported > 0 && `imported ${plural(result.imported, "song")}`,
      result.failed > 0 && `${result.failed} failed`,
      result.unmatched > 0 && `${plural(result.unmatched, "file")} not matched`,
    ],
    "Nothing new to import.",
  );
}

export function describeRss(result: RssSyncResult): string {
  return sentence(
    [
      result.stored > 0 && `found ${plural(result.stored, "new release")}`,
      result.grabbed > 0 && `grabbed ${result.grabbed}`,
      result.errors.length > 0 && plural(result.errors.length, "indexer problem"),
    ],
    `Checked ${plural(result.items, "release")}; none match your wanted tracks.`,
  );
}

export function describeMetadata(result: MetadataResult): string {
  return sentence(
    [
      result.albums > 0 && `refreshed ${plural(result.albums, "album")}`,
      result.merged > 0 && `moved ${plural(result.merged, "song")} to the right album`,
      result.not_found > 0 && `${result.not_found} not on MusicBrainz`,
      result.errors.length > 0 && plural(result.errors.length, "problem"),
    ],
    "No albums to clean up.",
  );
}
