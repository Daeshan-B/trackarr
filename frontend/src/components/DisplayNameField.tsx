export default function DisplayNameField({
  value,
  onChange,
}: {
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="field">
      <span className="field-label">Display name</span>
      <input
        type="text"
        autoComplete="given-name"
        maxLength={64}
        required
        placeholder="Your first name"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
      <span className="field-hint">Your first name. This is what Trackarr shows.</span>
    </label>
  );
}
