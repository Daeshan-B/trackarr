export type SortDir = "asc" | "desc";

export default function SortHeader<Key extends string>({
  label,
  sortKey,
  active,
  dir,
  onSort,
}: {
  label: string;
  sortKey: Key;
  active: boolean;
  dir: SortDir;
  onSort: (key: Key) => void;
}) {
  return (
    <th aria-sort={active ? (dir === "asc" ? "ascending" : "descending") : undefined}>
      <button
        type="button"
        className={`sort-button ${active ? "active" : ""}`}
        onClick={() => onSort(sortKey)}
      >
        {label}
        <span className="sort-arrow">{active ? (dir === "asc" ? "▲" : "▼") : "↕"}</span>
      </button>
    </th>
  );
}
