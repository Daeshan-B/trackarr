import { useState, type FormEvent } from "react";
import { api, type User } from "../api";
import { errorMessage } from "../messages";
import DisplayNameField from "./DisplayNameField";
import { Alert } from "./ui";

/** Lets people choose their own login. The first time, it also asks their name. */
export default function LoginForm({
  user,
  onSaved,
}: {
  user: User;
  onSaved: (user: User) => void;
}) {
  const [current, setCurrent] = useState("");
  const [displayName, setDisplayName] = useState(user.display_name ?? "");
  const [username, setUsername] = useState(user.username);
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (password !== repeat) {
      setError("The new passwords don’t match.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const saved = await api.changeLogin({
        current_password: current,
        username,
        password,
        display_name: user.must_change ? displayName : undefined,
      });
      setCurrent("");
      setPassword("");
      setRepeat("");
      onSaved(saved);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className="login-form" onSubmit={submit}>
      {error && <Alert kind="error">{error}</Alert>}
      {user.must_change && <DisplayNameField value={displayName} onChange={setDisplayName} />}
      <label className="field">
        <span className="field-label">Username</span>
        <input
          type="text"
          autoComplete="username"
          autoCapitalize="none"
          maxLength={64}
          required
          value={username}
          onChange={(event) => setUsername(event.target.value)}
        />
        <span className="field-hint">You sign in with this.</span>
      </label>
      <label className="field">
        <span className="field-label">Current password</span>
        <input
          type="password"
          autoComplete="current-password"
          required
          value={current}
          onChange={(event) => setCurrent(event.target.value)}
        />
      </label>
      <label className="field">
        <span className="field-label">
          New password{user.must_change ? "" : " (leave empty to keep yours)"}
        </span>
        <input
          type="password"
          autoComplete="new-password"
          minLength={8}
          required={user.must_change}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <span className="field-hint">At least 8 characters.</span>
      </label>
      <label className="field">
        <span className="field-label">Repeat new password</span>
        <input
          type="password"
          autoComplete="new-password"
          required={user.must_change || password !== ""}
          value={repeat}
          onChange={(event) => setRepeat(event.target.value)}
        />
      </label>
      <button className="btn btn-primary" type="submit" disabled={saving}>
        {saving ? "Saving…" : "Save"}
      </button>
    </form>
  );
}
