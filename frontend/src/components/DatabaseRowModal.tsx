import { useEffect, useState, type FormEvent } from "react";
import { api, type DatabaseColumn, type DatabaseRow, type DatabaseValue } from "../api";
import { Alert } from "./ui";

/** Form text for a value; an empty box means "no value" for nullable columns. */
function toText(value: DatabaseValue): string {
  if (value === null) return "";
  return typeof value === "object" ? JSON.stringify(value, null, 2) : String(value);
}

function fromText(column: DatabaseColumn, text: string): DatabaseValue {
  if (text === "" && (column.nullable || column.kind !== "text")) return null;
  return column.kind === "boolean" ? text === "true" : text;
}

export default function DatabaseRowModal({
  table,
  columns,
  row,
  onClose,
  onSaved,
}: {
  table: string;
  columns: DatabaseColumn[];
  row: DatabaseRow;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [form, setForm] = useState<Record<string, string>>(() =>
    Object.fromEntries(columns.map((column) => [column.name, toText(row[column.name])])),
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    document.addEventListener("keydown", onKey);
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = previous;
    };
  }, [onClose]);

  // Only send what changed, so background updates to other columns survive.
  const changed = columns.filter(
    (column) => column.editable && form[column.name] !== toText(row[column.name]),
  );

  async function save(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await api.updateDatabaseRow(
        table,
        row.id,
        Object.fromEntries(
          changed.map((column) => [column.name, fromText(column, form[column.name])]),
        ),
      );
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setSaving(false);
    }
  }

  function input(column: DatabaseColumn) {
    const value = form[column.name];
    const change = (next: string) => setForm((prev) => ({ ...prev, [column.name]: next }));
    const options = column.kind === "boolean" ? ["true", "false"] : column.choices;
    if (options) {
      return (
        <select
          value={value}
          disabled={!column.editable}
          onChange={(event) => change(event.target.value)}
        >
          {(column.nullable || !options.includes(value)) && (
            <option value={options.includes(value) ? "" : value}>{value || "—"}</option>
          )}
          {options.map((option) => (
            <option key={option} value={option}>
              {option}
            </option>
          ))}
        </select>
      );
    }
    if (column.kind === "json" || value.length > 80) {
      return (
        <textarea
          rows={column.kind === "json" ? 6 : 3}
          value={value}
          disabled={!column.editable}
          spellCheck={false}
          onChange={(event) => change(event.target.value)}
        />
      );
    }
    return (
      <input
        type={column.kind === "integer" ? "number" : "text"}
        value={value}
        disabled={!column.editable}
        onChange={(event) => change(event.target.value)}
      />
    );
  }

  return (
    <div className="modal-backdrop">
      <form
        className="modal database-modal"
        role="dialog"
        aria-modal="true"
        aria-label={`Edit row ${row.id}`}
        onSubmit={save}
      >
        <header className="modal-header">
          <h2>
            Edit {table.replace(/_/g, " ")} #{row.id}
          </h2>
          <button type="button" className="modal-close" onClick={onClose} aria-label="Close">
            ×
          </button>
        </header>
        <div className="modal-body">
          {error && <Alert kind="error">{error}</Alert>}
          <div className="form-grid">
            {columns.map((column) => (
              <label
                key={column.name}
                className={
                  column.kind === "json" || toText(row[column.name]).length > 80
                    ? "field field-wide"
                    : "field"
                }
              >
                <span className="field-label">
                  {column.name}
                  {column.nullable ? " (optional)" : ""}
                </span>
                {input(column)}
              </label>
            ))}
          </div>
        </div>
        <footer className="modal-footer">
          <button type="button" className="btn" onClick={onClose}>
            Cancel
          </button>
          <button
            type="submit"
            className="btn btn-primary"
            disabled={saving || changed.length === 0}
          >
            {saving ? "Saving…" : "Save changes"}
          </button>
        </footer>
      </form>
    </div>
  );
}
