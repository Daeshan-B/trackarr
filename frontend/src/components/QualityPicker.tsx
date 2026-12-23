import type { QualityOptions } from "../api";
import { Panel } from "./ui";

const ANY = "any";

/** Chooses which audio qualities are allowed. ``value`` is "any" or a comma-separated list. */
export default function QualityPicker({
  options,
  value,
  onChange,
}: {
  options: QualityOptions;
  value: string;
  onChange: (value: string) => void;
}) {
  const all = options.groups.flatMap((group) => group.qualities);
  const allowed = new Set(value === ANY ? all : value.split(",").filter(Boolean));

  const preset = options.presets.find(
    (item) =>
      item.qualities.length === allowed.size &&
      item.qualities.every((quality) => allowed.has(quality)),
  );

  function save(next: Set<string>) {
    const names = all.filter((quality) => next.has(quality));
    onChange(names.length === all.length ? ANY : names.join(","));
  }

  function toggle(qualities: string[], on: boolean) {
    const next = new Set(allowed);
    qualities.forEach((quality) => (on ? next.add(quality) : next.delete(quality)));
    save(next);
  }

  return (
    <Panel title="Audio quality">
      <div className="form-grid">
        <label className="field">
          <span className="field-label">Profile</span>
          <select
            value={preset?.name ?? ""}
            onChange={(event) => {
              const chosen = options.presets.find((item) => item.name === event.target.value);
              if (chosen) save(new Set(chosen.qualities));
            }}
          >
            {!preset && <option value="">Custom</option>}
            {options.presets.map((item) => (
              <option key={item.name} value={item.name}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <p className="field-hint field-wide">
          Only ticked qualities appear in searches and get grabbed. Videos, books and other
          non-audio releases are always hidden.
        </p>
      </div>

      <div className="quality-groups">
        {options.groups.map((group) => {
          const count = group.qualities.filter((quality) => allowed.has(quality)).length;
          const full = count === group.qualities.length;
          return (
            <fieldset className="quality-group" key={group.name}>
              <legend>
                <label>
                  <input
                    type="checkbox"
                    checked={full}
                    ref={(input) => {
                      if (input) input.indeterminate = count > 0 && !full;
                    }}
                    onChange={() => toggle(group.qualities, !full)}
                  />
                  {group.name}
                </label>
              </legend>
              {group.qualities.map((quality) => (
                <label key={quality}>
                  <input
                    type="checkbox"
                    checked={allowed.has(quality)}
                    onChange={(event) => toggle([quality], event.target.checked)}
                  />
                  {quality}
                </label>
              ))}
            </fieldset>
          );
        })}
      </div>
    </Panel>
  );
}
