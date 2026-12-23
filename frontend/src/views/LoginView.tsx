import { useState, type FormEvent, type ReactNode } from "react";
import { api, type User } from "../api";
import { errorMessage } from "../messages";
import LoginForm from "../components/LoginForm";
import { Alert } from "../components/ui";

function LoginPage({ children }: { children: ReactNode }) {
  return (
    <main className="login-page">
      <div className="panel login-card">
        <img src="/logo.png" alt="" width={88} height={88} />
        {children}
      </div>
      <p className="muted login-credit">Created by: Daeshan</p>
    </main>
  );
}

export function SetupView({
  user,
  onDone,
  onSignOut,
}: {
  user: User;
  onDone: (user: User) => void;
  onSignOut: () => void;
}) {
  return (
    <LoginPage>
      <h1>Welcome to Trackarr</h1>
      <p className="muted">Tell us your name and choose your own login to continue.</p>
      <LoginForm user={user} onSaved={onDone} />
      <button type="button" className="link-button" onClick={onSignOut}>
        Sign out
      </button>
    </LoginPage>
  );
}

export default function LoginView({ onSignedIn }: { onSignedIn: (user: User) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onSignedIn(await api.login(username, password));
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  return (
    <LoginPage>
      <h1>Trackarr</h1>
      <form className="login-form" onSubmit={submit}>
        {error && <Alert kind="error">{error}</Alert>}
        <label className="field">
          <span className="field-label">Username</span>
          <input
            type="text"
            autoComplete="username"
            autoCapitalize="none"
            autoFocus
            required
            value={username}
            onChange={(event) => setUsername(event.target.value)}
          />
        </label>
        <label className="field">
          <span className="field-label">Password</span>
          <input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        <button className="btn btn-primary" type="submit" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </LoginPage>
  );
}
