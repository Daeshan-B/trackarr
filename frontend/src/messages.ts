import type { WantedSearchResult } from "./api";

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
